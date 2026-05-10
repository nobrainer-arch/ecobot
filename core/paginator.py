import discord


class Paginator(discord.ui.View):
    """
    Generic paginated view — used by inventory, market, leaderboard, badges.
    Subclass and override build_embed(page) to customise.
    """
    def __init__(self, author_id: int, pages: list, timeout: int = 120):
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.pages     = pages
        self.page      = 0
        self._update_buttons()

    def _update_buttons(self):
        self.prev_btn.disabled = self.page == 0
        self.next_btn.disabled = self.page >= len(self.pages) - 1
        self.page_btn.label    = f"{self.page + 1} / {len(self.pages)}"

    async def build_embed(self, page: int) -> discord.Embed:
        """Override in subclass."""
        raise NotImplementedError

    async def _go(self, inter: discord.Interaction, new_page: int):
        if inter.user.id != self.author_id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        self.page = new_page
        self._update_buttons()
        emb = await self.build_embed(self.page)
        await inter.response.edit_message(embed=emb, view=self)

    @discord.ui.button(label="◀", style=discord.ButtonStyle.secondary)
    async def prev_btn(self, inter: discord.Interaction, btn):
        await self._go(inter, max(0, self.page - 1))

    @discord.ui.button(label="1 / 1", style=discord.ButtonStyle.secondary, disabled=True)
    async def page_btn(self, inter: discord.Interaction, btn):
        pass

    @discord.ui.button(label="▶", style=discord.ButtonStyle.secondary)
    async def next_btn(self, inter: discord.Interaction, btn):
        await self._go(inter, min(len(self.pages) - 1, self.page + 1))

    @discord.ui.button(label="🔄", style=discord.ButtonStyle.secondary)
    async def refresh_btn(self, inter: discord.Interaction, btn):
        if inter.user.id != self.author_id:
            return await inter.response.send_message("Not your menu.", ephemeral=True)
        emb = await self.build_embed(self.page)
        await inter.response.edit_message(embed=emb, view=self)
