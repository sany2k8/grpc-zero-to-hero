"""Client interceptors that inject a bearer token into every outgoing RPC.

This is the plain-metadata approach; it works on insecure channels too.
Compare with grpc.access_token_call_credentials in client/demos/auth_tokens.py,
which achieves the same thing through the credentials machinery (TLS only).

Gotcha: grpc.aio sorts each interceptor instance into exactly ONE category
(if/elif over the four base classes), so a single class inheriting all four
would silently intercept only unary-unary calls. Hence one small class per
RPC kind and the auth_interceptors() factory that returns all four.
"""

import grpc


def _with_token(client_call_details, token: str):
    metadata = grpc.aio.Metadata(*(client_call_details.metadata or ()))
    metadata.add("authorization", f"Bearer {token}")
    return client_call_details._replace(metadata=metadata)


class _TokenUnaryUnary(grpc.aio.UnaryUnaryClientInterceptor):
    def __init__(self, token: str):
        self._token = token

    async def intercept_unary_unary(self, continuation, client_call_details, request):
        return await continuation(_with_token(client_call_details, self._token), request)


class _TokenUnaryStream(grpc.aio.UnaryStreamClientInterceptor):
    def __init__(self, token: str):
        self._token = token

    async def intercept_unary_stream(self, continuation, client_call_details, request):
        return await continuation(_with_token(client_call_details, self._token), request)


class _TokenStreamUnary(grpc.aio.StreamUnaryClientInterceptor):
    def __init__(self, token: str):
        self._token = token

    async def intercept_stream_unary(self, continuation, client_call_details, request_iterator):
        return await continuation(_with_token(client_call_details, self._token), request_iterator)


class _TokenStreamStream(grpc.aio.StreamStreamClientInterceptor):
    def __init__(self, token: str):
        self._token = token

    async def intercept_stream_stream(self, continuation, client_call_details, request_iterator):
        return await continuation(_with_token(client_call_details, self._token), request_iterator)


def auth_interceptors(token: str) -> list:
    """All four interceptor kinds, so every RPC shape carries the token."""
    return [
        _TokenUnaryUnary(token),
        _TokenUnaryStream(token),
        _TokenStreamUnary(token),
        _TokenStreamStream(token),
    ]
