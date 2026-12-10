from typing import Annotated

from fastapi import Depends

from app.modules.reporting.persistence.summary_repository import SqlSummaryRepository


def _summary_repository() -> SqlSummaryRepository:
    return SqlSummaryRepository()


SummaryRepositoryDep = Annotated[SqlSummaryRepository, Depends(_summary_repository)]
