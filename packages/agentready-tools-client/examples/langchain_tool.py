"""Expose AgentReady as a LangChain tool; invoke locally without an LLM."""

import asyncio
import json
import os

from _shared import args_for, make_client


async def run(args):
    async with make_client(args) as client:
        try:
            tool = client.as_langchain_tool()
        except ModuleNotFoundError as error:
            if error.name != "langchain_core":
                raise
            raise SystemExit(str(error)) from None
        result = await tool.ainvoke({"query": args.query})
    return {
        "mode": "live catalog" if args.live else "synthetic offline fixture",
        "tool": tool.name,
        **result,
    }


if __name__ == "__main__":
    # Running an example does not send LangSmith traces even if ambient CLI
    # settings enable them. The reusable SDK adapter leaves app policy alone.
    os.environ["LANGSMITH_TRACING_V2"] = "false"
    os.environ["LANGSMITH_TRACING"] = "false"
    args = args_for(__doc__)
    print(json.dumps(asyncio.run(run(args)), indent=2))
