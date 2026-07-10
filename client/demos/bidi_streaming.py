"""Bidirectional streaming (async): reads and writes are fully independent.
Instead of pairing each request with a response, the demo writes and reads
in separate tasks over the same call object.

Run:  uv run python -m client.demos.bidi_streaming
"""

import asyncio

from client.channel import insecure_channel
from client.demos._common import banner, demo_args
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


async def main(target: str) -> None:
    async with insecure_channel(target) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)

        banner("Chat: writer task and reader task run concurrently")
        call = stub.Chat()  # no request: we drive both directions ourselves

        async def writer():
            for text in ["hello", "say it again", "bye"]:
                message = streaming_pb2.ChatMessage(user="demo", text=text)
                message.sent_at.GetCurrentTime()
                await call.write(message)
                print(f"  >> sent: {text}")
                await asyncio.sleep(0.1)
            await call.done_writing()  # half-close: server sees end of input

        async def reader():
            # The server may send 0..n messages per request; the read loop
            # doesn't know or care about the write cadence.
            async for reply in call:
                print(f"  << recv: {reply.text}")

        await asyncio.gather(writer(), reader())
        print(f"final status: {(await call.code()).name}")


if __name__ == "__main__":
    args = demo_args(__doc__)
    asyncio.run(main(args.target))
