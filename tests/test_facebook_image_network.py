import errno
import urllib.error
from unittest.mock import patch
from types import SimpleNamespace

import pytest

from cleansing.download_images import _fetch_validated_image, _candidate_query
from tests.test_download_images import FakeResponse, PNG_BYTES


def test_ipv6_only_facebook_cache_uses_shared_cdn_with_signed_query():
    original = "https://scontent.fosu2-2.fna.fbcdn.net/photo.png?oh=signed&oe=123"
    with patch("cleansing.download_images.urllib.request.urlopen", side_effect=[
        urllib.error.URLError(OSError(errno.ENETUNREACH, "Network unreachable")),
        FakeResponse(),
    ]) as fetch:
        data, format_name = _fetch_validated_image(original)
    assert data == PNG_BYTES
    assert format_name == "PNG"
    assert fetch.call_args_list[1].args[0].full_url == "https://scontent.xx.fbcdn.net/photo.png?oh=signed&oe=123"


def test_image_queue_prioritizes_recent_listing_before_old_image_id():
    sql, _ = _candidate_query()
    assert "li.img_order ASC, l.crawled_at DESC, li.id DESC" in sql


def test_backfill_zero_downloads_after_attempts_alerts_and_fails():
    from cli.system import _cmd_download_images

    def failed_batch(**kwargs):
        kwargs["progress_callback"](5, 5, 0)
        return 0

    with patch("cli.system.init_schema"), patch(
        "cleansing.download_images.download_images", side_effect=failed_batch,
    ), patch("alerts.ops.send_ops_alert") as alert:
        with pytest.raises(RuntimeError, match="5 ảnh"):
            _cmd_download_images(SimpleNamespace(limit=5))
    alert.assert_called_once()
