import os

from celery import Celery

from backend.main import process_job
from backend.store import initialize

celery_app=Celery("ecosight",broker=os.environ["ECOSIGHT_REDIS_URL"])
celery_app.conf.update(task_ignore_result=True,task_time_limit=900,worker_prefetch_multiplier=1,
                       broker_connection_retry_on_startup=True,task_serializer="json",accept_content=["json"])


@celery_app.task(name="ecosight.process")
def run(job,payload):
    initialize()
    process_job(job,payload)
