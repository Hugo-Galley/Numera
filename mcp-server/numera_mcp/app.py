"""Assemblage du serveur MCP : enregistrement des outils, ressources et prompts, application HTTP."""
from typing import Any

import anyio.to_thread
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from numera_mcp import prompts, resources
from numera_mcp.api_client import api
from numera_mcp.auth import current_can_write
from numera_mcp.config import SERVER_NAME, TRANSPORT
from numera_mcp.tools import analytics, budget, budget_revue, classement, comptes, diversite, edits, etf, investissement, projections


class NumeraServer(MCPServer):
    """N'expose les outils d'écriture qu'à un token créé avec ce droit (confort : l'API refuse de toute façon)."""

    async def _can_write(self) -> bool:
        allowed = current_can_write.get()
        return await anyio.to_thread.run_sync(api.can_write) if allowed is None else allowed

    async def list_tools(self):
        tools = await super().list_tools()
        return tools if await self._can_write() else [t for t in tools if t.name not in edits.WRITE_TOOL_NAMES]

    async def call_tool(self, name: str, arguments: dict[str, Any], context=None):
        if name in edits.WRITE_TOOL_NAMES and not await self._can_write():
            raise ToolError("Ce token est en lecture seule : créez-en un qui autorise les modifications (Numera, Paramètres → Sécurité).")
        return await super().call_tool(name, arguments, context)


mcp = NumeraServer(SERVER_NAME)

for module in (resources, budget, budget_revue, comptes, investissement, etf, diversite, analytics, projections, classement, edits, prompts):
    module.register(mcp)


def http_app():
    """Application ASGI du transport HTTP configuré (avant le middleware d'authentification)."""
    # La protection DNS rebinding n'autorise que localhost ; derrière Nginx, l'hôte est le domaine public.
    # Inutile ici : l'accès repose sur un token bearer explicite, pas sur un accès réseau local.
    security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    if TRANSPORT == "streamable-http":
        # Sans état : chaque requête HTTP est autonome (pas d'affinité de session derrière Nginx)
        return mcp.streamable_http_app(stateless_http=True, transport_security=security)
    return mcp.sse_app(transport_security=security)
