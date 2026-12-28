import asyncio
import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from azure.core.exceptions import AzureError

import prepare_documents
from ingest_products import ingest, validate


class MemoryContainer:
    path = "/product_id"
    active = peak = 0
    fail = corrupt = False

    def __init__(self):
        self.rows = {}

    async def read(self):
        return {"partitionKey": {"paths": [self.path]}}

    async def upsert_item(self, body):
        self.active += 1
        self.peak = max(self.peak, self.active)
        await asyncio.sleep(0)
        self.active -= 1
        if self.fail and body["id"] == "P100":
            raise AzureError("Simulated failure")
        self.rows[body["id"]] = dict(body)

    async def query_items(self, query):
        for row in self.rows.values():
            yield dict(row, category="wrong") if self.corrupt else row


class TestIngestion(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = MemoryContainer()
        self.enterContext(redirect_stdout(io.StringIO()))
        tmp = self.enterContext(TemporaryDirectory())
        with patch.object(prepare_documents, "OUTPUT_FILE", Path(tmp) / "products.json"):
            self.docs = prepare_documents.prepare_documents()

    async def test_concurrency_and_repeat(self):
        self.assertEqual(len(self.docs), 100)
        await ingest(self.db, self.docs, 5)
        self.assertEqual(self.db.peak, 5)
        await ingest(self.db, self.docs, 5)
        self.assertEqual(len(self.db.rows), 100)

    async def test_invalid_partition(self):
        self.db.path = "/category"
        with self.assertRaises(ValueError):
            await ingest(self.db, self.docs)
        self.assertEqual(self.db.peak, 0)

    async def test_failed_write(self):
        self.db.fail = True
        with self.assertRaisesRegex(RuntimeError, "Partial"):
            await ingest(self.db, self.docs)
        self.assertEqual(len(self.db.rows), 99)

    async def test_readback_mismatch(self):
        self.db.corrupt = True
        with self.assertRaisesRegex(RuntimeError, "Stored data"):
            await ingest(self.db, self.docs)

    def test_invalid_input(self):
        doc = self.docs[0]
        for data in (
            [],
            [doc] * 1001,
            [doc, doc],
            [{}],
            [dict(doc, primary_metric=float("nan"))],
            [dict(doc, target_label=2)],
        ):
            with self.assertRaises(ValueError):
                validate(data)
