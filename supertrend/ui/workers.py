import logging

from PyQt5.QtCore import QObject, QRunnable, pyqtSignal

from ..charts import ChartUnavailable
from ..market.history import HistoryPreparationError


logger = logging.getLogger(__name__)


class WorkerSignals(QObject):
    finished = pyqtSignal(int, object, str)
    progress = pyqtSignal(object)


class Worker(QRunnable):
    def __init__(self, request_id, work, error_message, report_progress=False):
        super().__init__()
        self.request_id = request_id
        self.work = work
        self.error_message = error_message
        self.signals = WorkerSignals()
        self.report_progress = report_progress

    def run(self):
        try:
            result = self.work(progress=self.signals.progress.emit) if self.report_progress else self.work()
        except (ChartUnavailable, HistoryPreparationError) as exc:
            self.signals.finished.emit(self.request_id, None, str(exc))
        except Exception:
            logger.exception('Background task failed')
            self.signals.finished.emit(self.request_id, None, self.error_message)
        else:
            self.signals.finished.emit(self.request_id, result, '')
