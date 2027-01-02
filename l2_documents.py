"""Recherche bornée de PDF Commons à licence explicite, sans accès à la production."""
import argparse
from datetime import datetime, timezone
from html import unescape
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from l2_stage_io import ROOT, file_hash, put_bytes, report

API = "https://commons.wikimedia.org/w/api.php"
TERMS = ("centrifugal pump manual", "industrial compressor manual",
         "rolling bearing maintenance", "industrial valve manual", "electric motor maintenance")
LICENSE = re.compile(r"^https?://creativecommons\.org/(?:licenses/(?:by|by-sa)/(?:3\.0|4\.0)|publicdomain/zero/1\.0)/?$", re.I)
MAX_BYTES = 5 * 1024 * 1024
# Pistes officielles. L'accès public ne confère aucun droit de réutilisation.
OFFICIAL_CANDIDATES = (
    {"name": "APV Ws+ centrifugal pump IOM", "manufacturer": "SPX FLOW",
     "source_url": "https://www.spxflow.com/assets/original/apv-pumps-centrifugal-wsplus-381497-iom-us.pdf"},
)
# Fiche de licence examinée individuellement. Domaine public aux États-Unis.
REVIEWED_COMMONS = {
    "US-Army-Operator-and-Unit-Maintenance-Manual-Locomotive-Model-B-B-160-and-160-4GE747-A1-TM-55-2210-224-12.pdf":
    {"author": "HEADQUARTERS, DEPARTMENT OF THE ARMY", "license": "Public domain US — œuvre fédérale",
     "license_url": "https://www.law.cornell.edu/uscode/text/17/105",
     "review": "Fiche Commons : PD US Military, usage officiel fédéral ; portée américaine."}
}


def plain(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", str(value or ""))).split())


def allowed_url(url, hosts):
    p = urllib.parse.urlsplit(url)
    return p.scheme == "https" and p.hostname in hosts and not p.username and not p.password and p.port in (None, 443)


class RestrictedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_url(newurl, self.hosts):
            raise ValueError("Redirection hors des hôtes autorisés.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, hosts, limit):
    if not allowed_url(url, hosts):
        raise ValueError("URL non autorisée.")
    opener = urllib.request.build_opener(RestrictedRedirect(hosts))
    req = urllib.request.Request(url, headers={"User-Agent": "MAINTiDOC-L2-Research/1.0 (local document research)"})
    with opener.open(req, timeout=20) as response:
        if int(response.headers.get("Content-Length") or 0) > limit:
            raise ValueError("Taille distante excessive.")
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Taille distante excessive.")
        return data


def reviewed_license(title, info):
    item = REVIEWED_COMMONS.get(title.removeprefix("File:"))
    meta = info.get("extmetadata", {})
    field = lambda key: plain(meta.get(key, {}).get("value", ""))
    if (item and field("Artist") == item["author"] and field("LicenseShortName") == "Public domain"
            and not field("Restrictions") and info.get("mime") == "application/pdf"
            and 0 < info.get("size", 0) <= MAX_BYTES
            and allowed_url(info.get("url", ""), {"upload.wikimedia.org"})):
        return item
    return None


def eligible(info):
    meta = info.get("extmetadata", {})
    field = lambda key: plain(meta.get(key, {}).get("value", ""))
    license_url = field("LicenseUrl").strip()
    # Les restrictions ou licences multiples exigent une revue humaine.
    return (info.get("mime") == "application/pdf" and 0 < info.get("size", 0) <= MAX_BYTES
            and bool(LICENSE.fullmatch(license_url)) and bool(field("LicenseShortName"))
            and bool(field("Artist") or field("Attribution")) and not field("Restrictions")
            and allowed_url(info.get("url", ""), {"upload.wikimedia.org"}))


def discover(directory, download=False):
    directory = Path(directory)
    found, errors, seen = [], [], set()
    for term in (*TERMS, *("File:" + title for title in REVIEWED_COMMONS)):
        params = {"action": "query", "format": "json", "generator": "search",
                  "gsrnamespace": 6, "gsrlimit": 8, "gsrsearch": f"filetype:pdf {term}",
                  "prop": "imageinfo", "iiprop": "url|size|sha1|mime|extmetadata"}
        if term.startswith("File:"):
            params = {"action": "query", "format": "json", "titles": term,
                      "prop": "imageinfo", "iiprop": "url|size|sha1|mime|extmetadata"}
        try:
            raw = fetch(API + "?" + urllib.parse.urlencode(params), {"commons.wikimedia.org"}, 4 * 1024 * 1024)
            pages = json.loads(raw).get("query", {}).get("pages", {})
            for page in pages.values():
                title = page.get("title", "")
                if title in seen or not page.get("imageinfo"):
                    continue
                seen.add(title)
                info = page["imageinfo"][0]
                meta = info.get("extmetadata", {})
                field = lambda key: plain(meta.get(key, {}).get("value", ""))
                reviewed = reviewed_license(title, info)
                record = {"name": title.removeprefix("File:"), "manufacturer": "non déterminé",
                          "source_url": info.get("descriptionurl", ""), "file_url": info.get("url", ""),
                          "license": field("LicenseShortName"), "license_url": field("LicenseUrl"),
                          "attribution": field("Attribution") or field("Artist"),
                          "restrictions": field("Restrictions"), "size": info.get("size"),
                          "retrieved_at": datetime.now(timezone.utc).isoformat(),
                          "status": "license_declared" if eligible(info) else "rights_unverified",
                          "sha256": None, "pages": None, "figures": None}
                if reviewed:
                    record.update(license=reviewed["license"], license_url=reviewed["license_url"],
                                  license_review=reviewed["review"])
                if download and (eligible(info) or reviewed) and sum(r["status"] == "staged" for r in found) < 3:
                    try:
                        data = fetch(info["url"], {"upload.wikimedia.org"}, MAX_BYTES)
                        if not data.startswith(b"%PDF-") or len(data) != info["size"]:
                            raise ValueError("PDF ou taille non conforme.")
                        import hashlib
                        if re.fullmatch(r"[0-9a-fA-F]{40}", info.get("sha1", "")):
                            if hashlib.sha1(data).hexdigest() != info["sha1"].lower():
                                raise ValueError("Empreinte distante différente.")
                        from l2_stage_io import sha256
                        digest = sha256(data)
                        target = directory / "documents" / (digest + ".pdf")
                        existing = {file_hash(p) for p in Path("data").rglob("*.pdf")}
                        if digest in existing or any(r.get("sha256") == digest for r in found):
                            record.update(status="duplicate", sha256=digest)
                        else:
                            put_bytes(target, data)
                            import pymupdf
                            with pymupdf.open(stream=data, filetype="pdf") as doc:
                                figures = sum(bool(p.get_images(full=True) or p.get_drawings()) for p in doc)
                                record.update(status="staged", sha256=digest, pages=len(doc),
                                              figures=figures, local_file=str(target))
                    except Exception as exc:
                        record.update(status="download_error", error=type(exc).__name__)
                found.append(record)
        except Exception as exc:
            errors.append({"query": term, "error": type(exc).__name__, "detail": str(exc)[:160]})
    official = [{**c, "license": "non vérifiée", "status": "rights_unverified",
                 "retrieved_at": datetime.now(timezone.utc).isoformat(), "sha256": None,
                 "pages": None, "figures": None, "note": "Piste officielle, fichier non téléchargé."}
                for c in OFFICIAL_CANDIDATES]
    result = {"status": "completed" if any(r["status"] == "staged" for r in found) else "blocked",
              "source": "Wikimedia Commons API et pistes officielles", "documents": found,
              "official_candidates": official, "errors": errors,
              "note": "Licence déclarée par la fiche source. Aucun accès de production accordé."}
    report(directory / "documents", "Documents et licences de staging", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    discover(args.out, args.download)
