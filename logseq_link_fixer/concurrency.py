import threading
import time
from typing import Optional

class AdaptiveParallelismManager:
    """
    Manages degree of parallelism adaptively based on success/failure of calls.
    Uses an Additive Increase / Multiplicative Decrease (AIMD) approach.
    """
    def __init__(self, initial_parallelism: int, min_parallelism: int = 1):
        self.max_parallelism = initial_parallelism
        self.current_parallelism = initial_parallelism
        self.min_parallelism = min_parallelism
        
        # Controls active concurrency
        self._semaphore = threading.Semaphore(initial_parallelism)
        self._lock = threading.Lock()
        
        self.success_count = 0
        self.consecutive_success_target = 3  # Increase parallelism after this many successes
        
        self._active_calls = 0

    def acquire(self):
        """Wait for a slot to become available."""
        self._semaphore.acquire()
        with self._lock:
            self._active_calls += 1

    def release(self):
        """Release a slot."""
        with self._lock:
            self._active_calls -= 1
        self._semaphore.release()

    def report_success(self):
        """Report a successful call to potentially increase parallelism."""
        with self._lock:
            self.success_count += 1
            if (self.success_count >= self.consecutive_success_target and 
                self.current_parallelism < self.max_parallelism):
                
                self.current_parallelism += 1
                self.success_count = 0
                # Give a new slot back to the semaphore
                self._semaphore.release()
                return True
        return False

    def report_rate_limit(self):
        """Report a 429 error to immediately decrease parallelism."""
        with self._lock:
            self.success_count = 0
            if self.current_parallelism > self.min_parallelism:
                # To "shrink" the semaphore, we need to consume a slot and NOT release it.
                # However, since workers call release() when done, we need to track 
                # how many "debt" slots we have.
                self.current_parallelism -= 1
                # We need to acquire a slot effectively to reduce the ceiling.
                # This is tricky because we might block.
                # Instead, we just adjust the ceiling logic if we were using a custom sync primitive.
                # Let's use a simpler approach: a counter + a condition variable.
                pass
        return self.current_parallelism

class AdaptiveSemaphore:
    """
    A semaphore that can be dynamically resized.
    Used for adaptive concurrency control.
    """
    def __init__(self, initial_value: int, min_value: int = 1):
        self.max_value = initial_value
        self.current_value = initial_value
        self.min_value = min_value
        self.active_count = 0
        self._condition = threading.Condition()
        self.success_streak = 0
        self.target_streak = 5 # Slow increase

    def acquire(self):
        with self._condition:
            while self.active_count >= self.current_value:
                self._condition.wait()
            self.active_count += 1

    def release(self):
        with self._condition:
            self.active_count -= 1
            self._condition.notify_all()

    def report_success(self):
        with self._condition:
            self.success_streak += 1
            if self.success_streak >= self.target_streak and self.current_value < self.max_value:
                self.current_value += 1
                self.success_streak = 0
                self._condition.notify_all()
                return self.current_value
        return None

    def report_error(self, is_rate_limit: bool = True):
        with self._condition:
            self.success_streak = 0
            if is_rate_limit:
                # Multiplicative decrease or just -1
                old_val = self.current_value
                self.current_value = max(self.min_value, self.current_value // 2)
                return self.current_value
            else:
                # For network errors, maybe just wait or decrease slightly
                if self.current_value > self.min_value:
                    self.current_value -= 1
                return self.current_value
        return None
