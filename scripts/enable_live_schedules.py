"""Unpause only the two explicitly enabled Foody schedules; never trigger a run."""

import os

from airflow.models import DagModel
from airflow.utils.session import create_session


def main():
    enabled = {
        "foody_live_event_export": "FOODY_LIVE_EVENT_SYNC_ENABLED",
        "foody_cloud_incremental": "FOODY_CLOUD_INCREMENTAL_ENABLED",
    }
    with create_session() as session:
        for dag_id, flag in enabled.items():
            dag = session.query(DagModel).filter(DagModel.dag_id == dag_id).one_or_none()
            if dag is None:
                raise RuntimeError("Scheduler has not registered " + dag_id + " yet; retry startup")
            dag.is_paused = os.getenv(flag, "false").lower() != "true"
            print(dag_id + ": " + ("paused" if dag.is_paused else "scheduled"))


if __name__ == "__main__":
    main()
