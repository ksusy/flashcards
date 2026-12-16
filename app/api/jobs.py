import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Response

from app.api.deps import CurrentUser, Decks, Jobs, PathId, ReadScope, codes, current_user, or_404
from app.schemas.job import GenerateIn, JobPublic
from app.worker import enqueue

router = APIRouter(tags=["jobs"], dependencies=[Depends(current_user)], responses=codes(401))


def get_enqueue() -> Callable[[uuid.UUID], None]:
    return enqueue


@router.post(
    "/decks/{deck_id}/generations",
    status_code=202,
    summary="Згенерувати картки з матеріалу (у черзі)",
    description=(
        "Відповідає одразу 202 і Location на `/jobs/{id}`; картки створює робітник. "
        "`Idempotency-Key` (UUID) обов'язковий і стає id задачі: повтор повертає ту саму "
        "задачу, інший запит із тим самим ключем — 409."
    ),
    responses=codes(404, 409),
)
async def generate(
    deck_id: PathId,
    data: GenerateIn,
    jobs: Jobs,
    decks: Decks,
    user: CurrentUser,
    response: Response,
    background: BackgroundTasks,
    send: Annotated[Callable[[uuid.UUID], None], Depends(get_enqueue)],
    idempotency_key: Annotated[uuid.UUID, Header()],
) -> JobPublic:
    deck = or_404(await decks.get(deck_id, user.id), "колоду")
    job, created = await jobs.create(idempotency_key, user.id, deck, data.text)
    if created:
        # фонова задача виконується після COMMIT і відповіді: робітник гарантовано знайде рядок
        background.add_task(send, job.id)
    response.headers["Location"] = f"/api/v1/jobs/{job.id}"
    return JobPublic.model_validate(job)


@router.get("/jobs/{job_id}", summary="Стан задачі", responses=codes(404))
async def read(job_id: uuid.UUID, jobs: Jobs, scope: ReadScope) -> JobPublic:
    return JobPublic.model_validate(or_404(await jobs.get(job_id, scope), "задачу"))
