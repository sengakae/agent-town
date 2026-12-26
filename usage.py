"""How much of the user's Claude plan is used, as Claude Code itself reports it. Calls no model."""
import asyncio

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient

TIMEOUT_SECONDS = 30
WINDOWS = {"five_hour": "5-hour limit", "seven_day": "Weekly limit"}


async def read_usage() -> list[dict]:
    """The plan's limits, or an empty list for a login without them, such as an API key."""
    return limits_in(await asyncio.wait_for(_ask_claude_code(), TIMEOUT_SECONDS))


async def _ask_claude_code() -> dict:
    options = ClaudeAgentOptions(tools=[], setting_sources=[], strict_mcp_config=True)
    async with ClaudeSDKClient(options) as client:
        # shortcut: private SDK call, safe while requirements.txt pins the version; use a public one once it exists
        return await client._query._send_control_request({"subtype": "get_usage"})


def limits_in(report: dict) -> list[dict]:
    windows = report.get("rate_limits") or {}
    if report.get("rate_limits_available") and not windows:
        raise RuntimeError("Claude Code could not fetch the plan's limits")
    return [
        {"name": name, "percent": window["utilization"], "resets_at": window.get("resets_at")}
        for key, name in WINDOWS.items()
        if (window := windows.get(key)) and window.get("utilization") is not None
    ]
