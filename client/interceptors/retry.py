"""Client interceptor implementing retry with exponential backoff.

Application-level alternative to the channel's built-in retries (see
RETRY_SERVICE_CONFIG in client/channel.py). An interceptor gives you full
control -- custom backoff, jitter, logging, metrics -- at the cost of
re-sending the request yourself. Only retry codes that are safe for the
target RPC: UNAVAILABLE usually is, others depend on idempotency.
"""

import asyncio
import logging
import random

import grpc

log = logging.getLogger("client.retry")

RETRYABLE_CODES = frozenset({grpc.StatusCode.UNAVAILABLE})


class RetryInterceptor(grpc.aio.UnaryUnaryClientInterceptor):
    def __init__(
        self,
        max_attempts: int = 4,
        initial_backoff: float = 0.1,
        multiplier: float = 2.0,
        retryable_codes=RETRYABLE_CODES,
    ):
        self.max_attempts = max_attempts
        self.initial_backoff = initial_backoff
        self.multiplier = multiplier
        self.retryable_codes = retryable_codes

    async def intercept_unary_unary(self, continuation, client_call_details, request):
        backoff = self.initial_backoff
        for attempt in range(1, self.max_attempts + 1):
            try:
                call = await continuation(client_call_details, request)
                return await call
            except grpc.aio.AioRpcError as error:
                if error.code() not in self.retryable_codes or attempt == self.max_attempts:
                    raise
                # Full jitter avoids synchronized retry storms.
                delay = random.uniform(0, backoff)
                log.info(
                    "%s attempt %d/%d failed (%s), retrying in %.0fms",
                    client_call_details.method, attempt, self.max_attempts,
                    error.code().name, delay * 1000,
                )
                await asyncio.sleep(delay)
                backoff *= self.multiplier
