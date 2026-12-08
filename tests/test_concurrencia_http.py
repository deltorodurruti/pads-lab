"""Prueba la serialización HTTP real sin mandar cambios a Live."""
import concurrent.futures
import http.client
import json
import re
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import servidor
from app import jobs


class ConcurrentHTTPTest(unittest.TestCase):
    def test_five_requests_serialize_and_timeout_cannot_bypass_worker(self):
        release = threading.Event()
        entered = threading.Event()
        running = []
        worker_ids = []

        def work(job, data):
            running.append(job)
            worker_ids.append(threading.get_ident())
            entered.set()
            if not release.wait(5):
                raise RuntimeError('test worker timed out')

        with servidor.ThreadingHTTPServer(('127.0.0.1', 0), servidor.Manejador) as server:
            port = server.server_port
            # La validación del Host debe usar el puerto efímero asignado a este servidor.
            with patch.object(servidor, 'PUERTO', port), patch.object(jobs, '_correr_func'):
                jobs.set_correr_func(work)
                queue = jobs.JobQueue()
                with patch.object(servidor, 'job_queue', queue):
                    thread = threading.Thread(target=server.serve_forever, daemon=True)
                    thread.start()

                    def request(method, path, data=None, token=None):
                        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
                        try:
                            headers = {'Content-Type': 'application/json'}
                            if token is not None:
                                headers['X-Token'] = token
                            conn.request(method, path, data, headers)
                            response = conn.getresponse()
                            return response.status, response.read().decode()
                        finally:
                            conn.close()

                    try:
                        status, page = request('GET', '/')
                        self.assertEqual(status, 200)
                        match = re.search(r'window\.PADS_TOKEN\s*=\s*"([^"]+)"', page)
                        self.assertIsNotNone(match)
                        token = match.group(1)
                        self.assertNotEqual(token, '__TOKEN__')

                        def post(kind='pads_libres'):
                            return request('POST', '/api/trabajo',
                                           json.dumps({'tipo': kind}), token)

                        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                            responses = list(pool.map(lambda _: post(), range(5)))
                        self.assertEqual([status for status, _ in responses], [202] * 5)
                        ids = [json.loads(body)['id'] for _, body in responses]
                        self.assertEqual(len(set(ids)), 5)
                        self.assertTrue(entered.wait(1))
                        self.assertEqual(len(running), 1)

                        # Una búsqueda que vence y un reinicio no deben soltar al trabajador.
                        self.assertIsNone(queue.get('missing', timeout=0.05))
                        status, body = post('guitarra_original')
                        self.assertEqual(status, 202)
                        ids.append(json.loads(body)['id'])
                        self.assertEqual(len(running), 1)
                        self.assertFalse(release.is_set())
                        release.set()
                        queue._queue.join()
                        self.assertCountEqual([job.id for job in running], ids)
                        self.assertEqual(set(worker_ids), {queue._worker.ident})
                        self.assertTrue(all(queue.get(job_id).estado == 'listo' for job_id in ids))
                    finally:
                        release.set()
                        server.shutdown()
                        thread.join(timeout=3)
                        queue._queue.join()
                        queue.shutdown()
