"""Mesures locales facultatives de mémoire, sans modification du système."""
import threading
import time


class Monitor:
    def __init__(self):
        self.samples = []
        self.stop = threading.Event()
        self.thread = None
        self.psutil = None

    def sample(self):
        if self.psutil:
            try:
                proc = self.psutil.Process()
                processes = [proc] + proc.children(recursive=True)
                total = 0
                for p in processes:
                    try:
                        total += p.memory_info().rss
                    except self.psutil.Error:
                        pass
                self.samples.append(total)
            except self.psutil.Error:
                pass

    def __enter__(self):
        try:
            import psutil
            self.psutil = psutil
        except ImportError:
            pass
        self.start = time.perf_counter()
        self.sample()
        def loop():
            while not self.stop.wait(0.25):
                self.sample()
        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        self.sample()
        self.result = {"seconds": round(time.perf_counter() - self.start, 3),
                       "rss_before_bytes": self.samples[0] if self.samples else None,
                       "rss_after_bytes": self.samples[-1] if self.samples else None,
                       "rss_peak_sampled_bytes": max(self.samples) if self.samples else None,
                       "scope": "processus et descendants, échantillonnage 250 ms",
                       "ollama_server_memory": "non mesurée"}
