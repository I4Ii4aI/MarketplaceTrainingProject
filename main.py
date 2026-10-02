from fastapi import FastAPI

#from app.core.config import settings
#from app.core.logging import setup_logging
from app.api.v1 import router


#from app.db.session import engine


# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     setup_logging()
#     # тут можно прогреть пулы, запустить проверку Redis
#     yield
#     await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Marketplace Training",
        version="0.1.0",
        #lifespan=lifespan,
    )
    app.include_router(router, prefix="/api/v1")
    return app


app = create_app()