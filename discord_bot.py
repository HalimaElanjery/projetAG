"""Bot Discord à commandes privées pour MAINTiDOC."""
import os

import discord
from discord import app_commands

from messaging_service import MAX_PHOTO, MessagingError, MessagingService, account_token


def answer_text(result):
    lines = [f"Source {c['document']} v{c['version']} p.{c['page']}" for c in result.get("citations", [])[:5]]
    if result.get("uncertainty"):
        lines.append("Incertitude : " + result["uncertainty"])
    if result.get("clarification_question"):
        lines.append(result["clarification_question"])
    references = "\n".join(lines)[:800]
    answer = result.get("answer", "")[:max(0, 1880 - len(references))]
    return (answer + "\n" + references).strip() or "Aucune réponse."


def draft_text(result):
    draft = result.get("draft") or {}
    return (f"Dossier {result.get('thread_id', '')}\nÉquipement {draft.get('equipment_id', '')}"
            f"\nTitre {draft.get('title', '')}\nDescription\n{draft.get('description', '')}"
            f"\nÉtat {result.get('status', '')}")


class Confirmation(discord.ui.View):
    def __init__(self, service, user_id, guild_id, thread, digest):
        super().__init__(timeout=180)
        self.service, self.user_id, self.guild_id = service, user_id, guild_id
        self.thread, self.digest = thread, digest

    @discord.ui.button(label="Approuver ce contenu", style=discord.ButtonStyle.success)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id or interaction.guild_id != self.guild_id:
            await interaction.response.send_message("Action refusée.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            result = await self.service.call(self.user_id, self.guild_id, "approve", thread=self.thread,
                                             content_hash=self.digest)
            await interaction.followup.send(result.get("message", result.get("status", "Décision reçue.")),
                                            ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        except MessagingError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
        finally:
            self.stop()


class MaintiBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default(), allowed_mentions=discord.AllowedMentions.none())
        self.tree = app_commands.CommandTree(self)
        self.service = MessagingService()
        self.guild_id = int(os.environ["DISCORD_GUILD_ID"])
        self.register_commands()

    async def setup_hook(self):
        guild = discord.Object(id=self.guild_id)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)

    async def perform(self, interaction, action, **data):
        await interaction.response.defer(ephemeral=True)
        try:
            return await self.service.call(interaction.user.id, interaction.guild_id, action, **data)
        except MessagingError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return None

    async def send_result(self, interaction, text, **kwargs):
        await interaction.followup.send(text[:1950], ephemeral=True, allowed_mentions=discord.AllowedMentions.none(), **kwargs)

    def register_commands(self):
        @self.tree.command(name="start", description="Vérifier votre identité MAINTiDOC")
        async def start(interaction: discord.Interaction):
            r = await self.perform(interaction, "start")
            if r: await self.send_result(interaction, f"Identité {r['user_id']} — {r['role']}")

        @self.tree.command(name="ask", description="Poser une question documentaire")
        async def ask(interaction: discord.Interaction, question: str):
            r = await self.perform(interaction, "ask", question=question)
            if r: await self.send_result(interaction, answer_text(r))

        @self.tree.command(name="analyze", description="Analyser une photographie")
        async def analyze(interaction: discord.Interaction, photo: discord.Attachment,
                          question: str = "", description: str = ""):
            await interaction.response.defer(ephemeral=True)
            try:
                account_token(interaction.user.id, interaction.guild_id)
                if photo.size > MAX_PHOTO or photo.content_type not in ("image/jpeg", "image/png", "image/webp"):
                    raise MessagingError("Format ou taille de photographie refusé.")
                content = await photo.read()
                r = await self.service.call(interaction.user.id, interaction.guild_id, "photo", content=content,
                    name=photo.filename, mime=photo.content_type, question=question, description=description)
                await self.send_result(interaction, answer_text(r) + "\n" + "\n".join(r.get("visual_observations", [])))
            except (MessagingError, discord.HTTPException) as exc:
                await self.send_result(interaction, str(exc) if isinstance(exc, MessagingError) else "Lecture impossible.")

        @self.tree.command(name="history", description="Consulter l’historique d’un équipement")
        async def history(interaction: discord.Interaction, equipment: str):
            r = await self.perform(interaction, "history", equipment=equipment)
            if r: await self.send_result(interaction, "\n".join(f"{x.get('date')} · {x.get('summary')}" for x in r.get("interventions", [])) or "Aucun historique.")

        @self.tree.command(name="tickets", description="Consulter les tickets ouverts")
        async def tickets(interaction: discord.Interaction, equipment: str):
            r = await self.perform(interaction, "tickets", equipment=equipment)
            if r: await self.send_result(interaction, "\n".join(f"{x.get('id')} · {x.get('title')}" for x in r.get("tickets", [])) or "Aucun ticket ouvert.")

        @self.tree.command(name="create_ticket", description="Préparer un brouillon de ticket")
        async def create_ticket(interaction: discord.Interaction, question: str):
            r = await self.perform(interaction, "draft", question=question)
            if r: await self.send_result(interaction, draft_text(r))

        @self.tree.command(name="approve", description="Examiner puis approuver un brouillon")
        async def approve(interaction: discord.Interaction, thread: str):
            r = await self.perform(interaction, "view", thread=thread)
            if not r: return
            if not r.get("paused") or not r.get("content_hash"):
                await self.send_result(interaction, "Aucune approbation en attente.")
                return
            # Le brouillon entier est affiché avant le clic et l'empreinte reste liée au contenu.
            d = r["draft"]
            embed = discord.Embed(title=d["title"], description=d["description"])
            embed.add_field(name="Équipement", value=d["equipment_id"])
            await interaction.followup.send("Confirmez uniquement après lecture du brouillon.", embed=embed,
                view=Confirmation(self.service, interaction.user.id, interaction.guild_id, thread, r["content_hash"]), ephemeral=True)

        @self.tree.command(name="cancel", description="Annuler un brouillon en attente")
        async def cancel(interaction: discord.Interaction, thread: str):
            r = await self.perform(interaction, "view", thread=thread)
            if not r: return
            if not r.get("paused") or not r.get("content_hash"):
                await self.send_result(interaction, "Aucune approbation en attente.")
                return
            try:
                result = await self.service.call(interaction.user.id, interaction.guild_id, "cancel", thread=thread,
                                                 content_hash=r["content_hash"])
                await self.send_result(interaction, result.get("message", result["status"]))
            except MessagingError as exc:
                await self.send_result(interaction, str(exc))


if __name__ == "__main__":
    MaintiBot().run(os.environ["DISCORD_BOT_TOKEN"], log_handler=None)
