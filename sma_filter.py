class SMAFilter:
    # Create a moving-average filter with the requested window size.
    def __init__(self, window_size=5):
        self._window_size = window_size
        self._buffer = []

    # Add a sample and return the integer average of the current window.
    def update(self, sample):
        self._buffer.append(sample)

        if len(self._buffer) > self._window_size:
            self._buffer.pop(0)

        return sum(self._buffer) // len(self._buffer)
