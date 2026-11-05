from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, cast

import httpx
from keboola.component.exceptions import UserException
from langsmith import schemas as ls_schemas
from langsmith import utils as ls_utils
from langsmith.async_client import AsyncClient


class LangSmithClient(AsyncClient):
    def __init__(
        self,
        api_key: str,
        *,
        max_retries: int,
        api_url: Optional[str] = None,
        **client_kwargs: Any,
    ) -> None:
        retry_config = {"max_retries": max(0, max_retries)}
        super().__init__(
            api_key=api_key,
            api_url=api_url,
            retry_config=retry_config,
            timeout_ms=30000,
            **client_kwargs,
        )

    async def list_projects(self, limit: Optional[int] = None) -> List[Dict[str, Optional[str]]]:
        async def _request() -> List[Any]:
            per_page = min(limit, 100) if limit is not None else 100
            offset = 0
            fetched = 0
            projects: List[Any] = []

            while True:
                params: Dict[str, Any] = {
                    "limit": per_page,
                    "offset": offset,
                }
                response = await self._arequest_with_retries("GET", "/sessions", params=params)
                items = response.json()
                if not items:
                    break

                for item in items:
                    projects.append(
                        ls_schemas.TracerSessionResult(**item, _host_url=self._host_url)
                    )

                fetched += len(items)
                if limit is not None and fetched >= limit:
                    projects = projects[:limit]
                    break
                if len(items) < per_page:
                    break
                offset += len(items)

            return projects

        try:
            projects = await _request()
        except Exception as exc:  # pragma: no cover - defensive logging
            raise UserException(f"Failed to list LangSmith projects: {exc}") from exc

        normalised: List[Dict[str, Optional[str]]] = []
        for project in projects:
            name = getattr(project, "name", None) or getattr(project, "id", None)
            if not name:
                continue
            display_name = getattr(project, "display_name", None) or getattr(project, "name", None)
            normalised.append(
                {
                    "name": str(name),
                    "display_name": str(display_name) if display_name else str(name),
                    "description": getattr(project, "description", None),
                }
            )
        return normalised

    async def _arequest_with_retries(
        self,
        method: str,
        endpoint: str,
        **kwargs: Any,
    ) -> httpx.Response:
        """Make an async HTTP request with retries."""
        max_retries = cast(int, self._retry_config.get("max_retries", 3))

        # Python requests library used by the normal Client filters out params with None values
        # The httpx library does not. Filter them out here to keep behavior consistent
        if "params" in kwargs:
            params = kwargs["params"]
            filtered_params = {k: v for k, v in params.items() if v is not None}
            kwargs["params"] = filtered_params
        for attempt in range(max_retries):
            try:
                response = await self._client.request(method, endpoint, **kwargs)
                ls_utils.raise_for_status_with_text(response)
                return response
            except (httpx.HTTPStatusError, httpx.RequestError) as e:
                if attempt == max_retries - 1:
                    raise ls_utils.LangSmithConnectionError(f"Request error: {repr(e)}")
                logging.warning(f"Retry {attempt + 1}/{max_retries} after error: {repr(e)}")
                await asyncio.sleep(2**attempt)
        raise ls_utils.LangSmithAPIError("Unexpected error connecting to the LangSmith API")
