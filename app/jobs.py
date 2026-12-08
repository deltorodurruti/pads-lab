"""Cola de trabajos con un solo hilo trabajador: reemplaza el CERROJO que se soltaba en otro hilo."""
import threading
import queue
import uuid
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Callable

# _correr viene de servidor: se inyecta
_correr_func: Optional[Callable] = None


def set_correr_func(func: Callable):
    """Inyecta la función _correr de servidor."""
    global _correr_func
    _correr_func = func


@dataclass
class Trabajo:
    id: str
    tipo: str
    descripcion: str
    estado: str = "en curso"
    lineas: list = field(default_factory=list)
    resultado: Any = None
    inicio: float = field(default_factory=time.time)

    def log(self, texto):
        self.lineas.append(texto)

    def como_json(self):
        return {
            "id": self.id,
            "tipo": self.tipo,
            "descripcion": self.descripcion,
            "estado": self.estado,
            "lineas": self.lineas,
            "resultado": self.resultado,
            "segundos": round(time.time() - self.inicio, 2)
        }


class JobQueue:
    """Un solo hilo trabajador que procesa los trabajos en orden.

    Reemplaza el CERROJO que se tomaba en el hilo de la petición y se soltaba en el
    del trabajador: si el trabajador se caía, el cerrojo quedaba tomado para siempre.
    """

    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        self._jobs: Dict[str, Trabajo] = {}
        self._jobs_lock = threading.Lock()
        self._pending = 0
        # Live es uno solo: el trabajador lo toma durante cada trabajo, y tocar un pad o mover un control
        # (que no pasan por la cola) lo piden con espera corta en vez de escribir en Live al mismo tiempo.
        self.live_lock = threading.Lock()
        self.en_curso: Optional[Trabajo] = None
        self._worker = threading.Thread(target=self._run, daemon=True, name="JobWorker")
        self._shutdown = threading.Event()
        self._worker.start()

    def enqueue(self, datos: dict) -> str:
        """Agrega un trabajo a la cola. Devuelve su id enseguida."""
        job_id = uuid.uuid4().hex[:10]
        t = Trabajo(job_id, datos.get("tipo", "?"), datos.get("descripcion", ""))
        with self._jobs_lock:
            if self._pending >= 20:
                raise RuntimeError("Hay demasiados cambios en espera")
            self._jobs[job_id] = t
            self._queue.put((t, datos))
            self._pending += 1
        return job_id

    def get(self, job_id: str, timeout: float = 5.0) -> Optional[Trabajo]:
        """El trabajo con ese id; espera hasta `timeout` a que exista."""
        deadline = time.monotonic() + timeout
        while True:
            with self._jobs_lock:
                trabajo = self._jobs.get(job_id)
            if trabajo is not None or time.monotonic() >= deadline:
                return trabajo
            time.sleep(0.01)

    def shutdown(self):
        """Avisa al trabajador que pare y lo espera."""
        self._shutdown.set()
        self._worker.join(timeout=2.0)

    def _run(self):
        """Ciclo del trabajador: un solo hilo, dueño de todo lo que toca Live."""
        while not self._shutdown.is_set():
            try:
                # Espera un trabajo con tiempo límite para revisar si hay que parar
                t, datos = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            try:
                correr = _correr_func
                if correr is None:
                    raise RuntimeError("_correr function not injected")
                with self.live_lock:
                    self.en_curso = t
                    try:
                        correr(t, datos)
                    finally:
                        self.en_curso = None
                # Solo pasa a "listo" si _correr_func no lo dejó en "error"
                if t.estado == "en curso":
                    t.estado = "listo"
            except Exception as e:
                t.resultado = {"mensaje": str(e)}
                t.log(f"ERROR: {e}")
                t.estado = "error"
            finally:
                self._queue.task_done()
                with self._jobs_lock:
                    self._pending -= 1
                self._purge_finished()

    def _purge_finished(self):
        """Conserva los 100 resultados terminados más recientes."""
        with self._jobs_lock:
            terminados = [job_id for job_id, job in self._jobs.items()
                          if job.estado != "en curso"]
            for job_id in terminados[:-100]:
                del self._jobs[job_id]


# Instancia global, por compatibilidad con el código anterior
job_queue = JobQueue()
