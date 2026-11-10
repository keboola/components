"""LangSmith trace extractor component."""

from __future__ import annotations

import asyncio
import csv
import logging
from collections import deque
from datetime import datetime, timedelta
from typing import Any, Deque, List, Optional, Tuple

from keboola.component.base import ComponentBase, sync_action
from keboola.component.exceptions import UserException
from keboola.component.sync_actions import SelectElement

from configuration import Configuration
from langsmith_client import LangSmithClient
from run_transformer import (
    RUN_COLUMNS,
    feedback_to_row,
    run_to_row,
)

logging.getLogger("httpx").setLevel(logging.ERROR)

FEEDBACK_COLUMNS: list[str] = [
    "comment",
    "comparative_experiment_id",
    "correction",
    "created_at",
    "error",
    "feedback_config",
    "feedback_group_id",
    "feedback_source",
    "id",
    "key",
    "modified_at",
    "run_id",
    "score",
    "session_id",
    "trace_id",
    "value",
]

STATE_CURSOR_KEY = "cursor"
BatchEntry = Tuple[Any, Optional[datetime]]


def _parse_state_cursor(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized)


def _run_cursor_timestamp(run) -> Optional[datetime]:
    for attribute in ("end_time", "created_at", "start_time"):
        candidate = getattr(run, attribute, None)
        if isinstance(candidate, datetime):
            return candidate
    return None


class Component(ComponentBase):
    def __init__(self) -> None:
        super().__init__()

    def _build_client(self, params: Configuration) -> LangSmithClient:
        return LangSmithClient(
            api_key=params.langsmith_api_key,
            max_retries=params.max_retries,
            api_url=params.langsmith_api_url,
        )

    def run(self) -> None:
        params = Configuration(**self.configuration.parameters)
        feedback_batch_size = params.feedback_batch_size

        state = self.get_state_file()
        last_cursor: Optional[datetime] = None
        cursor_value = state.get(STATE_CURSOR_KEY) if isinstance(state, dict) else None
        if isinstance(cursor_value, str) and cursor_value:
            last_cursor = _parse_state_cursor(cursor_value)

        start_time, end_time = params.date_range()
        effective_start = start_time
        if last_cursor and last_cursor > effective_start:
            effective_start = last_cursor

        raw_projects = params.projects()
        projects = list(raw_projects) if raw_projects is not None else []
        if not projects:
            projects = [None]

        final_end = end_time or (
            datetime.now(start_time.tzinfo) if start_time.tzinfo else datetime.now()
        )
        if final_end <= effective_start:
            final_end = effective_start + timedelta(hours=1)

        traces_table = self.create_out_table_definition(
            "runs.csv",
            primary_key=["id"],
            incremental=True,
        )
        feedback_table = self.create_out_table_definition(
            "langsmith_feedback.csv",
            primary_key=["id", "run_id"],
            incremental=True,
        )

        newest_cursor: Optional[datetime] = last_cursor
        trace_rows_written = 0
        feedback_rows_written = 0

        with (
            open(traces_table.full_path, mode="w", encoding="utf-8", newline="") as traces_file,
            open(feedback_table.full_path, mode="w", encoding="utf-8", newline="") as feedback_file,
        ):
            traces_writer = csv.DictWriter(
                traces_file, fieldnames=RUN_COLUMNS, extrasaction="ignore"
            )
            feedback_writer = csv.DictWriter(
                feedback_file, fieldnames=FEEDBACK_COLUMNS, extrasaction="ignore"
            )
            traces_writer.writeheader()
            feedback_writer.writeheader()

            (
                trace_rows_written,
                feedback_rows_written,
                newest_cursor,
            ) = asyncio.run(
                self._process_projects_async(
                    params=params,
                    feedback_batch_size=feedback_batch_size,
                    projects=projects,
                    start_time=effective_start,
                    end_time=final_end,
                    last_cursor=last_cursor,
                    traces_writer=traces_writer,
                    feedback_writer=feedback_writer,
                    initial_cursor=newest_cursor,
                )
            )

        self.write_manifest(traces_table)
        self.write_manifest(feedback_table)

        if newest_cursor and newest_cursor != last_cursor:
            self.write_state_file({STATE_CURSOR_KEY: newest_cursor.isoformat()})

        logging.info(
            "Wrote %s run rows and %s feedback rows",
            trace_rows_written,
            feedback_rows_written,
        )

    async def _process_projects_async(
        self,
        *,
        params: Configuration,
        feedback_batch_size: int,
        projects: list[Optional[str]],
        start_time: datetime,
        end_time: datetime,
        last_cursor: Optional[datetime],
        traces_writer: csv.DictWriter,
        feedback_writer: csv.DictWriter,
        initial_cursor: Optional[datetime],
    ) -> Tuple[int, int, Optional[datetime]]:
        trace_rows_written = 0
        feedback_rows_written = 0
        newest_cursor = initial_cursor

        async with self._build_client(params) as client:
            batch: Deque[BatchEntry] = deque()

            for project_hint in projects:
                logging.info(
                    "Processing %s from %s -> %s",
                    project_hint or "<all projects>",
                    start_time.isoformat(),
                    end_time.isoformat(),
                )
                params_dict = {
                    "project_name": project_hint,
                    "start_time": start_time,
                    "end_time": end_time,
                }
                fetched = 0
                async for run in client.list_runs(**params_dict):
                    cursor_candidate = _run_cursor_timestamp(run)
                    if last_cursor and cursor_candidate and cursor_candidate <= last_cursor:
                        continue
                    run_id = run.id
                    if not run_id:
                        logging.debug("Omitting run without identifier: %s", run)
                        continue
                    batch.append((run, cursor_candidate))
                    fetched += 1
                    if len(batch) >= feedback_batch_size:
                        logging.info(
                            "Fetched so far: %s for project %s",
                            fetched,
                            project_hint or "<all projects>",
                        )
                        (
                            trace_rows_written,
                            feedback_rows_written,
                            newest_cursor,
                        ) = await self._drain_batch(
                            client=client,
                            batch=batch,
                            traces_writer=traces_writer,
                            feedback_writer=feedback_writer,
                            trace_rows_written=trace_rows_written,
                            feedback_rows_written=feedback_rows_written,
                            newest_cursor=newest_cursor,
                        )

                if fetched == 0:
                    logging.info(
                        "No runs returned for %s in requested range",
                        project_hint or "<all projects>",
                    )
                else:
                    logging.info(
                        "Fetched %s runs for %s in requested range",
                        fetched,
                        project_hint or "<all projects>",
                    )

            if batch:
                (
                    trace_rows_written,
                    feedback_rows_written,
                    newest_cursor,
                ) = await self._drain_batch(
                    client=client,
                    batch=batch,
                    traces_writer=traces_writer,
                    feedback_writer=feedback_writer,
                    trace_rows_written=trace_rows_written,
                    feedback_rows_written=feedback_rows_written,
                    newest_cursor=newest_cursor,
                )

        return trace_rows_written, feedback_rows_written, newest_cursor

    async def _drain_batch(
        self,
        *,
        client: LangSmithClient,
        batch: Deque[BatchEntry],
        traces_writer: csv.DictWriter,
        feedback_writer: csv.DictWriter,
        trace_rows_written: int,
        feedback_rows_written: int,
        newest_cursor: Optional[datetime],
    ) -> Tuple[int, int, Optional[datetime]]:
        if not batch:
            return trace_rows_written, feedback_rows_written, newest_cursor

        chunk = batch
        trace_rows_written, newest_cursor, run_ids = self._flush_run_rows(
            chunk=chunk,
            traces_writer=traces_writer,
            trace_rows_written=trace_rows_written,
            newest_cursor=newest_cursor,
        )
        feedback_rows_written = await self._flush_feedback_rows(
            client=client,
            run_ids=run_ids,
            feedback_writer=feedback_writer,
            feedback_rows_written=feedback_rows_written,
        )
        return trace_rows_written, feedback_rows_written, newest_cursor

    @staticmethod
    def _flush_run_rows(
        *,
        chunk: Deque[BatchEntry],
        traces_writer: csv.DictWriter,
        trace_rows_written: int,
        newest_cursor: Optional[datetime],
    ) -> Tuple[int, Optional[datetime], List[str]]:
        run_ids: List[str] = []
        while chunk:
            run, cursor_candidate = chunk.popleft()
            trace_row = run_to_row(run)
            traces_writer.writerow(trace_row)
            trace_rows_written += 1

            if cursor_candidate and (newest_cursor is None or cursor_candidate > newest_cursor):
                newest_cursor = cursor_candidate

            run_id = getattr(run, "id", None)
            if run_id is not None:
                run_ids.append(str(run_id))

        return trace_rows_written, newest_cursor, run_ids

    async def _flush_feedback_rows(
        self,
        *,
        client: LangSmithClient,
        run_ids: List[str],
        feedback_writer: csv.DictWriter,
        feedback_rows_written: int,
    ) -> int:
        if not run_ids:
            return feedback_rows_written

        try:
            async for feedback in client.list_feedback(run_ids=run_ids):
                if feedback.run_id is None or feedback.id is None:
                    logging.debug(
                        "Skipping feedback without identifier for run %s", feedback.run_id
                    )
                    continue
                payload = feedback_to_row(feedback)
                feedback_writer.writerow(payload)
                feedback_rows_written += 1
        except Exception as exc:  # pragma: no cover - defensive logging
            logging.warning("Failed to fetch feedback batch: %s", exc)

        return feedback_rows_written

    def test_connection(self) -> None:
        params = Configuration(**self.configuration.parameters)
        asyncio.run(self._test_connection_async(params))

    async def _test_connection_async(self, params: Configuration) -> None:
        async with self._build_client(params) as client:
            await client.list_projects(limit=1)

    @sync_action("testConnection")
    def test_connection_action(self):
        self.test_connection()

    @sync_action("listProjects")
    def list_projects_action(self):
        params = Configuration(**self.configuration.parameters)
        try:
            self.test_connection()
        except Exception as e:
            raise UserException(f"Failed to verify credentials: {e}") from e

        projects = asyncio.run(self._list_projects_async(params))
        return [
            SelectElement(value=project["name"], label=project["display_name"])
            for project in projects
        ]

    async def _list_projects_async(self, params: Configuration) -> list[dict[str, Optional[str]]]:
        async with self._build_client(params) as client:
            return await client.list_projects()


if __name__ == "__main__":
    try:
        component = Component()
        component.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:  # pragma: no cover - defensive logging
        logging.exception(exc)
        exit(2)
