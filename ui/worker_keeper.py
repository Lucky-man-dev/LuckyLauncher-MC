"""Потоки, пережившие своё окно.

Дождаться работающего потока при закрытии окна — значит заморозить интерфейс на время сетевого запроса,
а удалять работающий QThread нельзя (процесс упадёт). Такие потоки держим здесь, пока они не завершатся."""

_LIVE = set()

def keep_until_finished(worker):
    if worker.isFinished():
        return
    _LIVE.add(worker)
    worker.finished.connect(lambda: _LIVE.discard(worker))
