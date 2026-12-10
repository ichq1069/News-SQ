from backend.app.core.platforms import PlatformId, get_platforms


def test_platform_registry_marks_xhs_and_douyin_enabled_others_coming_soon():
    platforms = get_platforms()
    by_id = {platform.id: platform for platform in platforms}

    assert by_id[PlatformId.XHS].enabled is True
    assert by_id[PlatformId.XHS].accent_color == "#ff2442"
    assert by_id[PlatformId.DOUYIN].enabled is True
    assert by_id[PlatformId.DOUYIN].status == "enabled"
    assert by_id[PlatformId.KUAISHOU].status == "coming_soon"
    assert by_id[PlatformId.INS].enabled is True
    assert by_id[PlatformId.INS].status == "enabled"
    assert by_id[PlatformId.X].enabled is True
    assert by_id[PlatformId.X].status == "enabled"
    assert by_id[PlatformId.STB].enabled is True
    assert by_id[PlatformId.STB].status == "enabled"
    assert by_id[PlatformId.STB].name_cn == "STB 图床"
    assert set(by_id) == {
        PlatformId.XHS,
        PlatformId.DOUYIN,
        PlatformId.KUAISHOU,
        PlatformId.WEIBO,
        PlatformId.XIANYU,
        PlatformId.TAOBAO,
        PlatformId.INS,
        PlatformId.X,
        PlatformId.STB,
    }
