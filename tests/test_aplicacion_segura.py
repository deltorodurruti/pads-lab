import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from servidor import instrumentos_live as live  # noqa: E402


class AplicacionTest(unittest.TestCase):
    def test_insercion_delante_del_ampli_no_se_reporta_como_correcta(self):
        with patch.object(live, "_dispositivos", side_effect=[["Twin"], ["Erosion", "Twin"]]), \
             patch.object(live.puente, "cmd") as cmd:
            with self.assertRaisesRegex(live.Fallo, "fuera de orden"):
                live._cargar(2, "fx", "Erosion")
            cmd.assert_called_once_with("load_browser_item", track_index=2, item_uri="fx", append_device=True, timeout=90)
