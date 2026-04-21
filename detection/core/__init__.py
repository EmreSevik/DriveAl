"""
DriverAlert AI — Detection Core
"""
from detection.core.detector import DriverDetector
from detection.core.alert_manager import AlertManager, AlertConfig

__all__ = ["DriverDetector", "AlertManager", "AlertConfig"]
