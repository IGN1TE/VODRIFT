import unittest
from app.hardware import recommended_profile

class HardwareProfileTests(unittest.TestCase):
    def test_low_memory_uses_lite(self):
        self.assertEqual(recommended_profile({"ram_gb": 8, "gpu": None}), "Lite")

    def test_gpu_and_memory_can_use_performance(self):
        self.assertEqual(recommended_profile({"ram_gb": 32, "gpu": "Example GPU"}), "Performance")

    def test_default_is_balanced(self):
        self.assertEqual(recommended_profile({"ram_gb": 16, "gpu": None}), "Balanced")

if __name__ == "__main__":
    unittest.main()
