"""
    .. module:: test_regressions
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Regression tests for the December 2026 fixes — v1alpha5
                   resource paths and project-scoped operations (MYT-656),
                   attach/detach without an operation id (MYT-781),
                   constructor aspects honoured (MYT-453), Aspects-driven
                   polling (D31) and Crusoe's request signature version 1.0
                   (MYT-172).

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


import base64
import hashlib
import hmac
import json
import urllib.parse

import requests_mock

from requests.exceptions import ConnectTimeout, ReadTimeout

from ccai import testbase

from ccai.errors.exceptions import SemanticError

from ccai.credentials.crusoeapikeycredential import CrusoeApiKeyCredential

from ccai.restclient.crusoe.aspectscrusoe import AspectsCrusoe
from ccai.restclient.crusoe.crusoeclient import (
    CRUSOE_API_BASE_LEAF, CRUSOE_API_HOST, CrusoeClient,
    canonicalize_query, compute_signature, decode_secret_key
)
from ccai.restclient.crusoe.exceptions.crusoeexceptions import CrusoeApiError
from ccai.restclient.crusoe.model.crusoeoperationresult import (
    CrusoeOperationResult
)
from ccai.restclient.crusoe.model.crusoetaskhandle import CrusoeTaskHandle
from ccai.restclient.crusoe.specs.crusoediskspec import CrusoeDiskSpec
from ccai.restclient.crusoe.specs.crusoesubnetspec import CrusoeSubnetSpec
from ccai.restclient.crusoe.specs.crusoevmlaunchspec import CrusoeVmLaunchSpec


BASE = "https://api.crusoecloud.com/v1alpha5"
VMS = "{}/projects/proj-1/compute/vms/instances".format(BASE)
DISKS = "{}/projects/proj-1/storage/disks".format(BASE)


def _client(*, aspects=None) -> CrusoeClient:
    credential = CrusoeApiKeyCredential(identifier="crusoe-test",
                                        categories=["cloud-venue"],
                                        access_key_id="AKID-TEST",
                                        secret="SECRET-TEST")
    if aspects is None:
        rtnval = CrusoeClient(credential=credential)
    else:
        rtnval = CrusoeClient(credential=credential, aspects=aspects)
    return rtnval


def _fast() -> AspectsCrusoe:
    rtnval = AspectsCrusoe(completion_interval=0.001, completion_timeout=2.0)
    return rtnval


# ----------------------------------------------------------------------
# MYT-656: v1alpha5 resource paths
# ----------------------------------------------------------------------

def test_default_host_and_base_path():
    client = _client()

    assert CRUSOE_API_HOST == "api.crusoecloud.com"
    assert CRUSOE_API_BASE_LEAF == "/v1alpha5"
    assert client.base_leaf == "/v1alpha5"
    return


def test_vm_paths_and_power_patch():
    client = _client()
    with requests_mock.Mocker() as mock:
        mock.get("{}/vm-1".format(VMS), json={"id": "vm-1", "name": "a"})
        mock.patch("{}/vm-1".format(VMS),
                   json={"operation": {"operation_id": "op-9",
                                       "state": "IN_PROGRESS"}})
        vm = client.vms.get(project_id="proj-1", vm_id="vm-1")
        handle = client.vms.power_off(project_id="proj-1", vm_id="vm-1")
        patch = mock.request_history[-1]

    assert vm.vm_id == "vm-1"
    assert patch.method == "PATCH"
    assert json.loads(patch.text) == {"action": "STOP"}
    assert handle.task_id() == "op-9"
    assert handle.project_id == "proj-1"
    assert handle.resource_type == "vm"
    return


def test_disk_create_and_attach_paths():
    client = _client()
    with requests_mock.Mocker() as mock:
        mock.get(DISKS, json={"items": []})
        mock.post(DISKS, json={"id": "disk-1", "name": "d",
                               "operation": {"operation_id": "op-1"}})
        mock.post("{}/vm-1/attach-disks".format(VMS),
                  json={"operation": {"operation_id": "op-2"}})
        spec = CrusoeDiskSpec(name="d", size_gib=10, location="us-east1-a")
        _, created = client.disks.create(project_id="proj-1", spec=spec)
        attached = client.disks.attach(project_id="proj-1", disk_id="disk-1",
                                       instance_id="vm-1")
        attach = mock.request_history[-1]

    assert created.resource_type == "disk"
    assert attached.resource_type == "vm"
    assert json.loads(attach.text) == {
        "attach_disks": [{"disk_id": "disk-1", "attachment_type": "data",
                          "mode": "read-write"}]}
    return


def test_network_ssh_key_and_image_paths():
    client = _client()
    with requests_mock.Mocker() as mock:
        mock.get("{}/projects/proj-1/networking/vpc-networks".format(BASE),
                 json={"items": []})
        mock.get("{}/projects/proj-1/networking/vpc-subnets".format(BASE),
                 json={"items": [
                     {"id": "sn-1", "name": "a", "cidr": "10.0.1.0/24",
                      "vpc_network_id": "vpc-1"},
                     {"id": "sn-2", "name": "b", "cidr": "10.1.1.0/24",
                      "vpc_network_id": "vpc-2"}]})
        mock.get("{}/users/ssh-keys".format(BASE), json={"items": []})
        mock.get("{}/compute/images".format(BASE), json={"items": []})
        client.vpcs.list(project_id="proj-1")
        subnets = client.subnets.list(project_id="proj-1", vpc_id="vpc-1")
        client.ssh_keys.list(project_id="proj-1")
        client.images.list(project_id="proj-1")

    assert [s.subnet_id for s in subnets] == ["sn-1"]
    return


def test_subnet_paths_require_a_project():
    client = _client()
    spec = CrusoeSubnetSpec(name="sn", cidr="10.0.1.0/24", vpc_id="vpc-1",
                            vpc_cidr="10.0.0.0/16", location="us-east1-a")
    with requests_mock.Mocker() as mock:
        with testbase.raises(SemanticError):
            client.subnets.create(spec=spec)
        with testbase.raises(SemanticError):
            client.subnets.list(vpc_id="vpc-1")
        assert len(mock.request_history) == 0
    return


def test_tagging_unsupported_types_raise_not_implemented():
    client = _client()
    with requests_mock.Mocker() as mock:
        mock.patch("{}/users/ssh-keys/key-1".format(BASE), json={})
        client.tags.apply(project_id="proj-1", resource_type="ssh-key",
                          resource_id="key-1", tags=[{"k": "v"}])
        with testbase.raises(NotImplementedError):
            client.tags.apply(project_id="proj-1",
                              resource_type="security-group",
                              resource_id="sg-1", tags=[{"k": "v"}])
        assert len(mock.request_history) == 1
    return


def test_operation_poll_is_project_and_resource_scoped():
    client = _client()
    with requests_mock.Mocker() as mock:
        mock.post(VMS, json={"id": "vm-1", "name": "a",
                             "operation": {"operation_id": "op-1"}})
        mock.get("{}/operations/op-1".format(VMS),
                 json={"operation_id": "op-1", "state": "SUCCEEDED"})
        spec = CrusoeVmLaunchSpec(name="a", instance_type="a100.1x",
                                  location="us-east1-a", image_id="img",
                                  subnet_id="sn-1")
        _, handle = client.vms.launch(project_id="proj-1", spec=spec)
        result = handle.wait(aspects=_fast())
        polled = mock.request_history[-1]

    assert polled.url == "{}/operations/op-1".format(VMS)
    assert handle.is_done() is True
    assert result.task_id == "op-1"
    return


# ----------------------------------------------------------------------
# MYT-781: an accepted attach without an operation id is a remote error
# ----------------------------------------------------------------------

def test_attach_without_operation_id_is_an_api_error():
    client = _client()
    with requests_mock.Mocker() as mock:
        mock.post("{}/vm-1/detach-disks".format(VMS), json={})
        with testbase.raises(CrusoeApiError):
            client.disks.detach(project_id="proj-1", disk_id="disk-1",
                                instance_id="vm-1")
        detach = mock.request_history[-1]

    assert json.loads(detach.text) == {"detach_disks": ["disk-1"]}
    return


# ----------------------------------------------------------------------
# MYT-453: the constructor aspects apply when a call omits aspects
# ----------------------------------------------------------------------

def test_constructor_aspects_apply_when_call_omits_them():
    aspects = AspectsCrusoe(page_size=7)
    client = _client(aspects=aspects)
    with requests_mock.Mocker() as mock:
        mock.get(VMS, json={"items": []})
        client.vms.list(project_id="proj-1")
        sent = mock.request_history[-1]

    assert sent.qs["page_size"] == ["7"]
    assert client.resolve_aspects(aspects=None) is aspects
    return


# ----------------------------------------------------------------------
# D31: which failed polls are repeated comes from the caller's aspects
# ----------------------------------------------------------------------

class _FlakyOperations:
    """
        An operations group whose polls raise the queued exceptions before
        answering with a terminal state.
    """

    def __init__(self, *, failures):
        self._failures = list(failures)
        self.calls = 0
        self.client = _client(aspects=_fast())
        return

    def get(self, *, operation_id, aspects):
        self.calls = self.calls + 1
        if len(self._failures) > 0:
            raise self._failures.pop(0)
        rtnval = CrusoeOperationResult(operation_id=operation_id,
                                       state="succeeded")
        return rtnval


def test_wait_repeats_an_allowed_connection_failure():
    group = _FlakyOperations(failures=[ConnectTimeout("connect")])
    handle = CrusoeTaskHandle(operation_id="op-1", operations_group=group)

    handle.wait(aspects=_fast())

    assert group.calls == 2
    assert handle.is_done() is True
    return


def test_wait_propagates_a_failure_the_aspects_do_not_allow():
    group = _FlakyOperations(failures=[ReadTimeout("read")])
    handle = CrusoeTaskHandle(operation_id="op-1", operations_group=group)

    with testbase.raises(ReadTimeout):
        handle.wait(aspects=_fast())

    assert group.calls == 1
    return


def test_wait_honours_allowed_connection_exceptions():
    group = _FlakyOperations(failures=[ReadTimeout("read")])
    handle = CrusoeTaskHandle(operation_id="op-1", operations_group=group)
    aspects = AspectsCrusoe(completion_interval=0.001, completion_timeout=2.0,
                            allowed_connection_exceptions=(ReadTimeout,))

    handle.wait(aspects=aspects)

    assert group.calls == 2
    return


def test_wait_without_aspects_uses_the_client_aspects():
    group = _FlakyOperations(failures=[])
    handle = CrusoeTaskHandle(operation_id="op-1", operations_group=group)

    handle.wait()

    assert handle.is_done() is True
    return


# ----------------------------------------------------------------------
# MYT-172: Crusoe request signature version 1.0
#
# Reference: https://docs.crusoe.ai/reference/api and Crusoe's own client
# (github.com/crusoecloud/client-go auth/auth.go).  Payload = URL path \n
# query sorted by name \n VERB \n X-Crusoe-Timestamp \n; key = the
# URL-safe base64 decoded secret; signature = HMAC-SHA256 as URL-safe base64
# without padding; 'Authorization: Bearer 1.0:<access key id>:<signature>'.
#
# The expected signatures below are known answers.  They were computed from
# that description outside this package, with 'openssl dgst -sha256 -mac
# HMAC' and again with the Python standard library, over the payload and
# key written out next to each one.
# ----------------------------------------------------------------------

# 32 key bytes whose URL-safe base64 text starts with '-_--', so decoding it
# with the standard alphabet gives a different key.
SIGNING_KEY = b"\xfb\xff\xbe" + b"0123456789abcdef0123456789abc"
SIGNING_SECRET = "-_--MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmM"

# The request of the worked example in Crusoe's documentation.
DOCS_TIMESTAMP = "2022-03-01T01:23:45+09:00"
DOCS_PARAMS = {"product_name": "a100.8x", "location": "us-northcentral1-a"}
DOCS_QUERY = "location=us-northcentral1-a&product_name=a100.8x"
# payload: "/v1/capacities\n" + DOCS_QUERY + "\nGET\n" + DOCS_TIMESTAMP + "\n"
DOCS_SIGNATURE = "5op8tESB8-uEpBB7MW11sWp9t-QNtoKBWzD4mz5VKTc"

OTHER_TIMESTAMP = "2026-12-05T10:11:12Z"
# payload: "/v1alpha5/projects/p-1/compute/vms/instances\n\nPOST\n"
#          + OTHER_TIMESTAMP + "\n"
NO_QUERY_SIGNATURE = "TvOfXdRyJaDB-4tCztF0W4a1KnnlSP-9kvUjKnMlpIE"
# payload: "/v1alpha5/projects/p 1/x\na=1&a=0&b=x+y%2Fz\nGET\n"
#          + OTHER_TIMESTAMP + "\n"
ESCAPED_SIGNATURE = "H_HIBj4EkV6Swjmtqfit02Ou_p3uyX1RnEJI1mOEJ0I"


def _signing_client(*, timestamp: str) -> CrusoeClient:
    credential = CrusoeApiKeyCredential(identifier="crusoe-test",
                                        categories=["cloud-venue"],
                                        access_key_id="AKID-TEST",
                                        secret=SIGNING_SECRET)
    rtnval = CrusoeClient(credential=credential)
    rtnval._timestamp = lambda: timestamp
    return rtnval


def _documented_signature(*, secret: str, path: str, query: str, verb: str,
                          timestamp: str) -> str:
    payload = "{}\n{}\n{}\n{}\n".format(path, query, verb, timestamp)
    key = base64.urlsafe_b64decode(secret + "=" * (-len(secret) % 4))
    digest = hmac.new(key, payload.encode("utf-8"), hashlib.sha256).digest()
    rtnval = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return rtnval


def test_secret_is_decoded_as_unpadded_urlsafe_base64():
    assert decode_secret_key(secret=SIGNING_SECRET) == SIGNING_KEY
    assert decode_secret_key(secret=SIGNING_SECRET + "=") == SIGNING_KEY
    return


def test_canonical_query_is_sorted_by_name_and_form_encoded():
    assert canonicalize_query(params=DOCS_PARAMS) == DOCS_QUERY
    assert canonicalize_query(params=None) == ""
    assert canonicalize_query(params={}) == ""

    # A None value is not sent, a list is sent once per item in its order.
    params = {"b": "x y/z", "skipped": None, "a": ["1", "0"]}
    assert canonicalize_query(params=params) == "a=1&a=0&b=x+y%2Fz"

    # Parameters already in the URL are sent before the ones in params.
    merged = canonicalize_query(params={"a": "1"}, url_query="c=3&a=0")
    assert merged == "a=0&a=1&c=3"
    return


def test_signature_matches_known_answers():
    docs = compute_signature(signing_key=SIGNING_KEY, path="/v1/capacities",
                             query=DOCS_QUERY, method="GET",
                             timestamp=DOCS_TIMESTAMP)
    assert docs == DOCS_SIGNATURE

    no_query = compute_signature(
        signing_key=SIGNING_KEY,
        path="/v1alpha5/projects/p-1/compute/vms/instances", query="",
        method="POST", timestamp=OTHER_TIMESTAMP)
    assert no_query == NO_QUERY_SIGNATURE
    return


def test_sign_request_known_answer_authorization():
    client = _signing_client(timestamp=DOCS_TIMESTAMP)

    headers = client.sign_request(method="get", leaf="/v1/capacities",
                                  params=DOCS_PARAMS)

    assert headers == {
        "X-Crusoe-Timestamp": DOCS_TIMESTAMP,
        "Authorization": "Bearer 1.0:AKID-TEST:{}".format(DOCS_SIGNATURE),
    }
    return


def test_sign_request_signs_decoded_path_and_encoded_query():
    client = _signing_client(timestamp=OTHER_TIMESTAMP)

    headers = client.sign_request(method="GET",
                                  leaf="/v1alpha5/projects/p%201/x",
                                  params={"b": "x y/z", "a": ["1", "0"]})

    assert headers["Authorization"] == \
        "Bearer 1.0:AKID-TEST:{}".format(ESCAPED_SIGNATURE)
    return


def test_request_authorization_follows_documented_scheme():
    client = _client()
    with requests_mock.Mocker() as mock:
        mock.get(requests_mock.ANY, json={"items": []})
        client.request(method="GET", leaf="/v1alpha5/projects/p-1/x",
                       params={"b": "2", "a": "1"})
        sent = mock.request_history[0]

    timestamp = sent.headers["X-Crusoe-Timestamp"]
    sent_url = urllib.parse.urlsplit(sent.url)
    canonical_query = "&".join(sorted(sent_url.query.split("&")))
    assert canonical_query == "a=1&b=2"

    expected = _documented_signature(secret="SECRET-TEST",
                                     path=sent_url.path,
                                     query=canonical_query, verb="GET",
                                     timestamp=timestamp)
    assert sent.headers["Authorization"] == \
        "Bearer 1.0:AKID-TEST:{}".format(expected)
    assert "X-Crusoe-Access-Key" not in sent.headers
    assert "X-Crusoe-Signature" not in sent.headers
    return
