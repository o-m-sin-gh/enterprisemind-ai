"""Checks against the real all-MiniLM-L6-v2 model. Downloads ~90 MB on first run, so they
only run when EM_RUN_MODEL_TESTS=1 (PowerShell: $env:EM_RUN_MODEL_TESTS = "1")."""

import os

import numpy as np
import pytest

from enterprisemind.embeddings.encoder import SentenceTransformerEncoder

pytestmark = [
    pytest.mark.model,
    pytest.mark.skipif(
        os.environ.get("EM_RUN_MODEL_TESTS") != "1", reason="set EM_RUN_MODEL_TESTS=1"
    ),
]


@pytest.fixture(scope="module")
def enc():
    return SentenceTransformerEncoder()


def test_dimension_normalisation_and_limits(enc):
    v = enc.encode(["annual leave policy", "vpn error"])
    assert v.shape == (2, 384) and v.dtype == np.float32
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-5)
    assert enc.max_tokens == 254


def test_paraphrase_is_closer_than_unrelated_text(enc):
    q, para, other = enc.encode(
        [
            "How many vacation days do I get?",
            "Employees receive 18 days of annual leave per year.",
            "Switch the VPN client to SSL mode.",
        ]
    )
    assert q @ para > q @ other


def test_batch_and_single_encoding_agree(enc):
    batch = enc.encode(["a policy sentence", "another one"])
    assert np.allclose(batch[0], enc.encode_query("a policy sentence"), atol=1e-5)


def test_tokenizer_spans_cover_text(enc):
    tok = enc.span_tokenizer()
    spans = tok.token_spans("VPN-809 reimbursement")
    assert spans[0][0] == 0 and spans[-1][1] == len("VPN-809 reimbursement")
    assert tok.count("VPN-809 reimbursement") == len(spans)


def test_cross_encoder_prefers_the_answering_passage():
    from enterprisemind.retrieval.hybrid import CrossEncoderReranker

    rr = CrossEncoderReranker()
    scores = rr.score(
        "How many days of annual leave do employees get?",
        [
            "Leave Policy > Annual Leave\nEmployees receive 18 days of paid annual leave.",
            "VPN Guide > Error 809\nSwitch the VPN client to SSL mode.",
        ],
    )
    assert len(scores) == 2 and scores[0] > scores[1]
    assert rr.score("anything", []) == []
