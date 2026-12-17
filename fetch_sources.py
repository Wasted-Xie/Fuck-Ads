# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Wasted-Xie
#
# 本脚本采用 MIT 许可，详见仓库根目录 LICENSE 文件。
# 注意：脚本生成的 out/ 规则产物汇编自多个上游黑名单，其许可为 GPL-3.0，
#       详见 LICENSE-GPL-3.0 与 README「许可协议」一节。
# fetch_sources.py
# 下载全部上游源：3 个主源 -> raw/，18 个附加源 -> sources/
#
# 行为约定（与 merge/build 脚本的缓存保护逻辑一致）：
#   - 直连优先（GitHub Actions 环境直连 GitHub 畅通），失败后依次尝试镜像
#   - 下载失败、响应为空、或新内容异常小（< 缓存的一半）时，保留已有缓存文件，
#     使规则集保持稳定、不产生无意义的提交
#   - 主源失败（且无缓存）为致命错误；附加源失败仅告警并继续
#
# 用法: python3 fetch_sources.py

import os
import sys
import time
import urllib.request
import urllib.error

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE_DIR, "Cache", "raw")
EXTRA_DIR = os.path.join(BASE_DIR, "Cache", "sources")
PRO_EXTRA_DIR = os.path.join(BASE_DIR, "Cache", "sources_pro")
APPEND_DIR = os.path.join(BASE_DIR, "Cache", "append")

UA = "Mozilla/5.0 (compatible; fuck-ads-updater/1.0)"
TIMEOUT = 45
RETRIES = 2
MIRROR_TEMPLATES = (
    "https://gh-proxy.com/{url}",
    "https://gh.ddlc.top/{url}",
    "https://gh.con.sh/{url}",
    "https://ghproxy.cn/{url}",
    "https://ghfast.top/{url}",
)

# 主源：任一失败（且无缓存）即视为致命错误
PRIMARY_SOURCES = (
    ("filter_11.txt", (
        "https://adguardteam.github.io/HostlistsRegistry/assets/filter_11.txt",
    )),
    ("goodbyeads_dns.txt", (
        "https://raw.githubusercontent.com/8680/GOODBYEADS/master/data/rules/dns.txt",
        "https://ghfast.top/raw.githubusercontent.com/8680/GOODBYEADS/master/data/rules/dns.txt",
    )),
    ("adblockdns.txt", (
        "https://raw.githubusercontent.com/217heidai/adblockfilters/main/rules/adblockdns.txt",
    )),
)

# 附加源（Full 版使用）：失败仅告警；GitHub 源自动附加镜像回退
EXTRA_SOURCES = (
    ("yhosts.txt", "https://raw.githubusercontent.com/VeleSila/yhosts/master/hosts"),
    ("ad-wars.txt", "https://raw.githubusercontent.com/jdlingyu/ad-wars/master/hosts"),
    ("1024_hosts.txt", "https://raw.githubusercontent.com/Goooler/1024_hosts/master/hosts"),
    ("adaway.txt", "https://raw.githubusercontent.com/AdAway/adaway.github.io/master/hosts.txt"),
    ("youslist.txt", "https://raw.githubusercontent.com/yous/YousList/master/hosts.txt"),
    ("stevenblack.txt", "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"),
    ("xinggsf-rule.txt", "https://raw.githubusercontent.com/xinggsf/Adblock-Plus-Rule/master/rule.txt"),
    ("xinggsf-mv.txt", "https://raw.githubusercontent.com/xinggsf/Adblock-Plus-Rule/master/mv.txt"),
    ("adgk.txt", "https://raw.githubusercontent.com/banbendalao/ADgk/master/ADgk.txt"),
    ("cjx-annoyance.txt", "https://raw.githubusercontent.com/cjx82630/cjxlist/master/cjx-annoyance.txt"),
    ("anti-ad.txt", "https://raw.githubusercontent.com/privacy-protection-tools/anti-AD/master/anti-ad-adguard.txt"),
    ("mvps.txt", "https://winhelp2002.mvps.org/hosts.txt"),
    ("abp-easyprivacy.txt", "https://easylist-downloads.adblockplus.org/easyprivacy.txt"),
    ("easylist.txt", "https://easylist.to/easylist/easylist.txt"),
    ("easylist-privacy.txt", "https://easylist.to/easylist/easyprivacy.txt"),
    ("easylistchina.txt", "https://easylist-downloads.adblockplus.org/easylistchina.txt"),
    ("idontcarecookies.txt", "https://www.i-dont-care-about-cookies.eu/abp/"),
    ("antiadblock.txt", "https://easylist-downloads.adblockplus.org/antiadblockfilters.txt"),
)

# Pro 版专用附加源（10 个）：取自 BlueSkyXN/AdGuardHomeRules 引用但本项目原先未使用的列表。
# 单独存放在 Cache/sources_pro/，只有 Pro 版读取，Full 版不碰。
PRO_EXTRA_SOURCES = (
    ("halflife.txt", "https://raw.githubusercontent.com/sbwml/halflife-list/master/ad.txt"),
    ("awavenue.txt", "https://raw.githubusercontent.com/TG-Twilight/AWAvenue-Ads-Rule/main/AWAvenue-Ads-Rule.txt"),
    ("spam404.txt", "https://raw.githubusercontent.com/Spam404/lists/master/main-blacklist.txt"),
    ("peterlowe.txt",
     "https://pgl.yoyo.org/adservers/serverlist.php?hostformat=hosts&showintro=0&mimetype=plaintext"),
    ("danpollock.txt", "https://someonewhocares.org/hosts/zero/hosts"),
    ("nocoin.txt", "https://raw.githubusercontent.com/hoshsadiq/adblock-nocoin-list/master/hosts.txt"),
    ("neohosts.txt", "https://raw.githubusercontent.com/neoFelhz/neohosts/gh-pages/basic/hosts.txt"),
    ("scamblocklist.txt", "https://raw.githubusercontent.com/durablenapkin/scamblocklist/master/hosts.txt"),
    ("adguard-chinese.txt", "https://filters.adtidy.org/extension/ublock/filters/224.txt"),
    # Hblock 官方站点 hblock.molinero.dev 在部分网络不可达，
    # 改用其官方镜像项目 hectorm/hmirror 提供的同源数据（纯域名格式，体积更小）
    ("hblock.txt", "https://raw.githubusercontent.com/hectorm/hmirror/master/data/molinero.dev/list.txt"),
)

# lite 版专用上游（217 Lite，仅国内域名）。
# 仅供 build_lite.py 使用，全量流程（merge_dedup.py）不读取它。
LITE_SOURCES = (
    ("adblockdnslite.txt",
     "https://raw.githubusercontent.com/217heidai/adblockfilters/main/rules/adblockdnslite.txt"),
)

# 追加源（append/）：原样追加到四份产物末尾，不做任何清洗。
# shiyi 是 GOODBYEADS 的补充集（只收录上游没有的条目与误杀修复），
# 分 block / allow 两个文件，均为 AdGuard 语法且拦截规则统一带 $important。
# 按文件名排序后依次追加，所以 block 在前、allow 在后。
APPEND_SOURCES = (
    ("shiyi-block.txt",
     "https://raw.githubusercontent.com/liuzq2002/shiyi/main/shiyi-block.txt"),
    ("shiyi-allow.txt",
     "https://raw.githubusercontent.com/liuzq2002/shiyi/main/shiyi-allow.txt"),
)


def with_mirrors(url):
    """为 GitHub raw 地址补充镜像候选（直连优先）"""
    candidates = [url]
    if "raw.githubusercontent.com" in url:
        candidates += [tpl.format(url=url) for tpl in MIRROR_TEMPLATES]
    return candidates


def http_get(url):
    """返回响应字节；失败返回 None"""
    for attempt in range(RETRIES):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                if resp.status != 200:
                    raise urllib.error.HTTPError(url, resp.status, "bad status", resp.headers, None)
                return resp.read()
        except Exception:                              # noqa: BLE001 - 网络异常种类多，统一处理
            if attempt + 1 < RETRIES:
                time.sleep(2)
    return None


def fetch_one(name, urls, dest_dir, critical):
    """下载单个源；返回 'updated' / 'cached' / 'missing'"""
    dest = os.path.join(dest_dir, name)
    last_error = None

    for url in urls:
        data = http_get(url)
        if not data:
            continue

        size = len(data)
        if os.path.exists(dest):
            old_size = os.path.getsize(dest)
            if size < old_size // 2:
                print(f"[WARN] {name}: new copy {size} bytes vs cached {old_size} bytes - keeping cached copy")
                return "cached"

        tmp = dest + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, dest)
        print(f"[OK]   {name}: {size} bytes")
        return "updated"

    if os.path.exists(dest):
        print(f"[WARN] {name}: download failed - keeping cached copy")
        return "cached"
    if critical:
        print(f"[ERROR] {name}: download failed and no cache available", file=sys.stderr)
    else:
        print(f"[WARN] {name}: download failed and no cache - source omitted")
    return "missing"


def prune_stale(dest_dir, expected_names):
    """删除目录中不属于本版本的 .txt 文件。

    必要性：Actions 的 actions/cache 会恢复上一次运行的同名目录，若源在不同
    版本间调整过归属，旧文件会残留并污染构建结果（例如 Full 版误纳入 Pro 源）。
    """
    if not os.path.isdir(dest_dir):
        return
    for fn in sorted(os.listdir(dest_dir)):
        if not fn.endswith(".txt"):
            continue
        if fn not in expected_names:
            path = os.path.join(dest_dir, fn)
            os.remove(path)
            print(f"[PRUNE] {os.path.basename(dest_dir)}/{fn} - not part of this version")


def main():
    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(EXTRA_DIR, exist_ok=True)
    os.makedirs(PRO_EXTRA_DIR, exist_ok=True)
    os.makedirs(APPEND_DIR, exist_ok=True)

    # 清理各目录中的残留源，避免历史缓存影响本次构建
    prune_stale(RAW_DIR, {n for n, _ in PRIMARY_SOURCES} | {n for n, _ in LITE_SOURCES})
    prune_stale(EXTRA_DIR, {n for n, _ in EXTRA_SOURCES})
    prune_stale(PRO_EXTRA_DIR, {n for n, _ in PRO_EXTRA_SOURCES})
    prune_stale(APPEND_DIR, {n for n, _ in APPEND_SOURCES})

    stats = {"updated": 0, "cached": 0, "missing": 0}
    critical_missing = []

    print("==== primary sources (raw/) ====")
    for name, urls in PRIMARY_SOURCES:
        candidates = []
        for url in urls:
            candidates.extend(with_mirrors(url))
        result = fetch_one(name, candidates, RAW_DIR, critical=True)
        stats[result] += 1
        if result == "missing":
            critical_missing.append(name)

    print("==== extra sources (sources/) ====")
    for name, url in EXTRA_SOURCES:
        result = fetch_one(name, with_mirrors(url), EXTRA_DIR, critical=False)
        stats[result] += 1

    print("==== pro-only extra sources (sources_pro/) ====")
    for name, url in PRO_EXTRA_SOURCES:
        result = fetch_one(name, with_mirrors(url), PRO_EXTRA_DIR, critical=False)
        stats[result] += 1

    print("==== lite sources (raw/) ====")
    for name, url in LITE_SOURCES:
        result = fetch_one(name, with_mirrors(url), RAW_DIR, critical=False)
        stats[result] += 1

    print("==== append sources (append/) ====")
    for name, url in APPEND_SOURCES:
        result = fetch_one(name, with_mirrors(url), APPEND_DIR, critical=False)
        stats[result] += 1

    print("==== fetch summary ====")
    print(f"updated : {stats['updated']}")
    print(f"cached  : {stats['cached']}")
    print(f"missing : {stats['missing']}")

    if critical_missing:
        print(f"[ERROR] critical sources unavailable: {', '.join(critical_missing)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
