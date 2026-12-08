"""El trabajador termina y serializa los trabajos sin tocar Live."""
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from app import jobs


def test_errors_survive_and_worker_continues():
    def run(job, data):
        if data["tipo"] == "reported":
            job.resultado = {"mensaje": "invalid selection"}
            job.estado = "error"
        elif data["tipo"] == "raised":
            raise ValueError("invalid action")

    with patch.object(jobs, "_correr_func", run):
        queue = jobs.JobQueue()
        try:
            reported_id, raised_id, success_id = [queue.enqueue({"tipo": kind})
                                         for kind in ("reported", "raised", "success")]
            queue._queue.join()
            reported, raised, success = [queue.get(job_id, timeout=0) for job_id in (reported_id, raised_id, success_id)]
            assert reported.estado == raised.estado == "error"
            assert reported.resultado == {"mensaje": "invalid selection"}
            assert raised.resultado == {"mensaje": "invalid action"}
            assert success.estado == "listo"
            assert queue.get(success.id, timeout=0) is success
        finally:
            queue.shutdown()


def test_concurrent_submissions_use_one_worker():
    entered = threading.Event()
    release = threading.Event()
    processed = []

    def run(job, data):
        entered.set()
        assert release.wait(3)
        processed.append((job.id, threading.get_ident()))

    with patch.object(jobs, "_correr_func", run):
        queue = jobs.JobQueue()
        try:
            with ThreadPoolExecutor(max_workers=8) as pool:
                submitted = list(pool.map(lambda _: queue.enqueue({"tipo": "test"}), range(20)))
            assert entered.wait(1)
            assert all(queue.get(job_id, timeout=0) is not None for job_id in submitted)
            release.set()
            queue._queue.join()
            assert len({job_id for job_id, _ in processed}) == 20
            assert {worker for _, worker in processed} == {queue._worker.ident}
            assert all(queue.get(job_id, timeout=0).estado == "listo" for job_id in submitted)
        finally:
            release.set()
            queue.shutdown()


def test_la_cola_rechaza_mas_de_20_pendientes():
    entered = threading.Event()
    release = threading.Event()

    def run(job, data):
        entered.set()
        release.wait(3)

    with patch.object(jobs, "_correr_func", run):
        queue = jobs.JobQueue()
        try:
            first = queue.enqueue({"tipo": "test"})
            assert entered.wait(1)
            for _ in range(19):
                queue.enqueue({"tipo": "test"})
            try:
                queue.enqueue({"tipo": "test"})
            except RuntimeError as exc:
                assert str(exc) == "Hay demasiados cambios en espera"
            else:
                raise AssertionError("la cola aceptó el trabajo 21 pendiente")
            release.set()
            queue._queue.join()
            assert queue.get(first, timeout=0).estado == "listo"
        finally:
            release.set()
            queue.shutdown()


def test_se_purgan_los_trabajos_terminados():
    with patch.object(jobs, "_correr_func", lambda job, data: None):
        queue = jobs.JobQueue()
        try:
            ids = []
            for _ in range(6):
                ids.extend(queue.enqueue({"tipo": "test"}) for _ in range(20))
                queue._queue.join()
            ids.append(queue.enqueue({"tipo": "test"}))
            queue._queue.join()
            assert queue.get(ids[0], timeout=0) is None
            assert queue.get(ids[-1], timeout=0) is not None
        finally:
            queue.shutdown()
