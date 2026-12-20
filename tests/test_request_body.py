from __future__ import annotations

import unittest

from health_alerts_lab.request_body import RequestBodyTooLarge, read_bounded_body


class ReadBoundedBodyTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_multiple_chunks_within_limit(self) -> None:
        async def chunks():
            yield b'{"type":'
            yield b'"health.alert.triggered"}'

        self.assertEqual(await read_bounded_body(chunks(), 64), b'{"type":"health.alert.triggered"}')

    async def test_rejects_body_above_limit_across_chunks(self) -> None:
        async def chunks():
            yield b"1234"
            yield b"56"

        with self.assertRaisesRegex(RequestBodyTooLarge, "5-byte limit"):
            await read_bounded_body(chunks(), 5)

    async def test_accepts_exact_limit_and_empty_body(self) -> None:
        async def exact():
            yield b"12345"

        async def empty():
            if False:
                yield b""

        self.assertEqual(await read_bounded_body(exact(), 5), b"12345")
        self.assertEqual(await read_bounded_body(empty(), 5), b"")

    async def test_rejects_invalid_limit(self) -> None:
        async def chunks():
            yield b"data"

        for limit in (-1, True):
            with self.subTest(limit=limit), self.assertRaisesRegex(
                ValueError, "non-negative integer"
            ):
                await read_bounded_body(chunks(), limit)


if __name__ == "__main__":
    unittest.main()
