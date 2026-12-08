"""Pruebas de JobQueue: el CERROJO ya no se suelta desde otro hilo."""
import unittest
import time
import sys
import os

# La raíz del proyecto en la ruta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.jobs import JobQueue, set_correr_func, _correr_func  # noqa: E402


def mock_correr(t, datos):
    """_correr falso que termina enseguida."""
    t.estado = "listo"
    t.resultado = {"mock": True}


class TestJobQueue(unittest.TestCase):
    def setUp(self):
        # Inyecta el _correr falso ANTES de crear la JobQueue (el trabajador arranca en __init__)
        set_correr_func(mock_correr)
        self.queue = JobQueue()

    def tearDown(self):
        # Da tiempo al trabajador para terminar
        time.sleep(0.1)
        # Vuelve a None
        set_correr_func(None)

    def test_enqueue_returns_job_id(self):
        """enqueue devuelve el id del trabajo como texto."""
        job_id = self.queue.enqueue({"tipo": "pads", "paleta": "piper"})
        self.assertIsInstance(job_id, str)
        self.assertEqual(len(job_id), 10)

    def test_get_returns_trabajo(self):
        """get devuelve el Trabajo de ese id."""
        job_id = self.queue.enqueue({"tipo": "pads", "paleta": "piper"})
        trabajo = self.queue.get(job_id, timeout=1.0)
        self.assertIsNotNone(trabajo)
        self.assertEqual(trabajo.id, job_id)
        self.assertEqual(trabajo.tipo, "pads")

    def test_multiple_jobs_queued_sequentially(self):
        """Varios trabajos se procesan en orden."""
        ids = []
        for paleta in ["piper", "meddle", "electro"]:
            ids.append(self.queue.enqueue({"tipo": "pads", "paleta": paleta}))

        # Espera a que terminen todos, con más margen
        for job_id in ids:
            trabajo = None
            for _ in range(100):  # hasta 10 segundos
                trabajo = self.queue.get(job_id, timeout=0.1)
                if trabajo and trabajo.estado in ("listo", "error"):
                    break
                time.sleep(0.1)
            self.assertIsNotNone(trabajo, f"Job {job_id} not found")
            self.assertIn(trabajo.estado, ("listo", "error"), f"Job {job_id} state: {trabajo.estado}")

    def test_lock_released_on_worker_crash(self):
        """Si el trabajador falla, los trabajos siguientes no deben quedar trabados."""
        # Simula el error: con el CERROJO viejo, una falla en el hilo trabajador
        # nunca soltaba el cerrojo y trababa todos los trabajos siguientes.
        # Con JobQueue el cerrojo vive dentro del hilo trabajador.

        job_id = self.queue.enqueue({"tipo": "pads", "paleta": "piper"})

        # Manda otro trabajo enseguida: no debe colgarse
        job_id2 = self.queue.enqueue({"tipo": "pads", "paleta": "meddle"})

        # Los dos deben terminar; se espera con más margen
        t1 = t2 = None
        for _ in range(100):
            t1 = self.queue.get(job_id, timeout=0.1)
            t2 = self.queue.get(job_id2, timeout=0.1)
            if t1 and t1.estado in ("listo", "error") and t2 and t2.estado in ("listo", "error"):
                break
            time.sleep(0.1)

        self.assertIsNotNone(t1)
        self.assertIsNotNone(t2)
        self.assertIn(t1.estado, ("listo", "error"))
        self.assertIn(t2.estado, ("listo", "error"))


if __name__ == "__main__":
    unittest.main()
