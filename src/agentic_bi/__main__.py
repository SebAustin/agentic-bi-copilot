from __future__ import annotations

import asyncio

import structlog
import typer

from agentic_bi.graph import build_graph

log = structlog.get_logger(__name__)
app = typer.Typer()


@app.command()
def main(question: str = typer.Argument(..., help="Business question in plain English")) -> None:
    async def _run() -> None:
        graph = build_graph()
        state = await graph.ainvoke({"question": question})
        answer = state.get("answer")
        if answer:
            log.info("answer", result=answer.result_summary)
            for i, c in enumerate(answer.citations, 1):
                log.info("citation", n=i, metric=c.metric_name, text=c.cited_text[:80])
            if answer.tableau_view_url:
                log.info("tableau_url", url=answer.tableau_view_url)
        else:
            log.error("no_answer", error=state.get("error"))

    asyncio.run(_run())


if __name__ == "__main__":
    app()
