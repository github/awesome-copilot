#!/usr/bin/env python3
"""
Deterministic Chinese AI-flavor scanner (29 layered patterns + structural rhythm checks),
personal style profiler (with few-shot anchor extraction), and strict engineering gate verifier.
Zero external dependencies (Python 3 standard library only).
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple


PATTERNS: List[Tuple[str, str, int, str, int, str, str]] = [
    (
        "P01", "套话开头", 10, "high", 1,
        r"(?:在当今[^，。；\n]{0,12}的时代|随着[^，。；\n]{1,12}的(?:不断|持续|快速|飞速|深入|蓬勃)?(?:发展|推进|演进|普及|变化)|在这个(?:快速变化|充满机遇)的时代|近年来，随着)",
        "直接删掉宏大背景铺垫，从具体业务或结论切入",
    ),
    (
        "P02", "起跑式铺垫", 8, "high", 1,
        r"(?:让我们(?:一起)?深入(?:探讨|了解|看看)|接下来，?我们将|本文将(?:深入)?(?:探讨|剖析|介绍)|以下是你需要知道的|经过多方评估与深入分析)",
        "删掉预告句或空泛铺垫，直接给结论和正文",
    ),
    (
        "P03", "虚假对比", 9, "high", 1,
        r"(?:这?不仅(?:仅)?是[^，。；\n]{1,20}，?更是[^，。；\n]{1,25}|不只是[^，。；\n]{1,15}，?还是[^，。；\n]{1,20})",
        "检查前后两部分是否都有实质信息，若前半句是空话则直接删掉",
    ),
    (
        "P04", "意义拔高", 10, "high", 1,
        r"(?:标志着[^，。；\n]{1,20}的新(?:纪元|篇章|时代)|彰显了[^，。；\n]{1,20}的(?:追求|决心|实力)|开启了[^，。；\n]{1,20}的新(?:征程|阶段)|具有(?:里程碑|划时代)意义|协同增效|高质量发展)",
        "删除空泛赞美和口号，只保留实际发生的业务变化",
    ),
    (
        "P05", "职场黑话与AI空词", 6, "medium", 2,
        r"(?:至关重要|不可或缺|赋能|闭环|抓手|无缝衔接|全方位|多维度|深耕|重塑|生态体系|全新维度|痛点|底层逻辑|矩阵|颗粒度|沉淀|拉通|对齐|穿透|拆解|复用|链路|底座|基建|价值主张|核心竞争力|降本增效)",
        "用具体动作或大白话替代黑话（若为公司固定专有项目名则保留）",
    ),
    (
        "P06", "进行/予以+动词与官僚冗余", 5, "medium", 2,
        r"(?:对[^，。；\n]{1,15}(?:进行|予以|加以)(?:了|全面|深入|有效)?[\u4e00-\u9fff]{2,4}|进一步加强|切实提升|高度重视|积极推进)",
        "去掉'进行/予以/切实'，直接用核心动词作谓语（如'对方案进行评审' -> '评审方案'）",
    ),
    (
        "P07", "抽象主语与无生命拟人", 7, "medium", 2,
        r"(?:该(?:功能|方案|设计|机制|系统|方法|举措)的(?:引入|推出|落地|应用)(?:使得|让|极大地提升了)|这一(?:举措|趋势|现象)意味着|(?:数据|系统|方案|算法|报告)(?:告诉我们|致力于|旨在|赋予了))",
        "换成具体的人或团队做主语（如'用上这套方案后，我们...'）",
    ),
    (
        "P08", "值得注意的是/显而易见", 6, "medium", 2,
        r"(?:值得注意的是|需要指出的是|显而易见的是|不可否认的是|从某种意义上说|归根结底|事实上|换言之|不仅如此)",
        "直接删掉过渡套话，让后面的判断句自己说话",
    ),
    (
        "P09", "套话收尾与客服腔", 9, "high", 1,
        r"(?:总而言之|综上所述|展望未来|让我们拭目以待|期待更多可能|希望(?:以上内容|本文|这)对(?:您|你)有所帮助|如有任何问题，?(?:欢迎)?随时(?:与我)?联系|感谢您的理解与支持)",
        "删除空洞总结或千篇一律的客服结尾，用具体下一步或真实事项收尾",
    ),
    (
        "P10", "破折号滥用", 5, "medium", 2,
        r"——[^，。；\n]{2,30}——|——",
        "减少破折号制造悬念，改用逗号、括号或拆成两句话",
    ),
    (
        "P11", "四字词排比堆叠", 7, "medium", 2,
        r"[\u4e00-\u9fff]{4}[、，][\u4e00-\u9fff]{4}[、，][\u4e00-\u9fff]{4}",
        "若三项语义重叠则合并，改用具体事实或自然短语",
    ),
    (
        "P12", "机械逻辑连接", 4, "medium", 2,
        r"(?:^|\n)\s*(?:首先|其次|此外|另外|最后|因此|然而|与此同时)[，,]",
        "去掉不必要的段首机械排号，靠语序自然衔接",
    ),
    (
        "P13", "聊天与免责残留", 8, "high", 1,
        r"(?:好问题[！!]|当然可以[！!]|非常乐意为您|截至我的知识更新|作为(?:一个)?AI)",
        "删掉对话开场白和模型身份免责声明",
    ),
    (
        "P14", "装饰性Emoji过度", 4, "medium", 2,
        r"[🚀✨💡🔥📌🎯✅❌👉]",
        "正式办公汇报与邮件去掉装饰性Emoji，避免机器排版感",
    ),
    (
        "P15", "角色自居开头", 8, "high", 1,
        r"(?:作为一名|作为一个)[\u4e00-\u9fffA-Za-z]{2,12}[，,]",
        "删掉'作为一名XX'的强行角色定位，直接讲观点或业务",
    ),
    (
        "P16", "模糊权威与虚假共识", 8, "high", 1,
        r"(?:业界普遍认为|相关(?:专家|人士)指出|引发广泛关注|毋庸置疑|毫无疑问|众所周知)",
        "删掉空洞共识背书；有真实信源就写具体人名/机构，没有就直接陈述",
    ),
    (
        "P17", "限定词叠床架屋", 7, "high", 1,
        r"(?:也许可能会|或许能够|在一定程度上(?:可能|或许)|大概可能)",
        "只保留一个准确的限定词（如'可能'或'预计'），删掉重复堆叠",
    ),
    (
        "P18", "空洞程度副词堆叠", 4, "medium", 2,
        r"(?:极大地|显著地|有效地|切实地|充分地|稳步地|持续地|深度地)(?:提升|改善|促进|推动|增强|降低|优化)",
        "删掉空洞副词；有数据写具体比例，没数据直接用动词",
    ),
    (
        "P19", "欧化翻译腔句法", 5, "medium", 2,
        r"(?:通过[^，。；\n]{2,18}的方式来实现|在[^，。；\n]{2,15}的背景下|当你在[^，。；\n]{2,15}的时候，你会发现)",
        "改成直接的中文动宾句（如'用新脚本处理数据'）",
    ),
    (
        "P20", "英文冠词/复数直译", 4, "medium", 2,
        r"(?:一个全新的(?:视角|维度|方式|时代)|一种更(?:优雅|高效)的方式|(?:开发者|用户|员工|企业)们)",
        "去掉生硬的'一个/一种'和泛化'们'字",
    ),
    (
        "P21", "层叠的字长定语", 5, "medium", 2,
        r"(?:[^，。；\n]{2,10}的){3,}[^，。；\n]{2,10}",
        "超过3个'的'字连用时拆成短句，先说主干再补定语",
    ),
    (
        "P22", "被字句堆叠", 5, "medium", 2,
        r"被[^，。；\n]{1,15}被[^，。；\n]{1,15}",
        "同句出现多个'被'字时改为已知动作执行人的主动句",
    ),
    (
        "P23", "回避简单是有", 4, "medium", 2,
        r"(?:作为[^，。；\n]{1,12}的体现|提供了[^，。；\n]{1,10}的支持|呈现出[^，。；\n]{1,10}的态势)",
        "直接用'是/有/支持'把话说清楚",
    ),
    (
        "P24", "过度防御性澄清", 5, "medium", 2,
        r"(?:但这并不意味着|不能单凭此事认定|仍须谨慎解读|不应当将其理解为)",
        "若前文未引发真实争议，删掉多余的防御性免责半句",
    ),
    (
        "P25", "粗体冒号列表病", 4, "medium", 2,
        r"(?:^|\n)\s*(?:[-*]\s*)?\*\*[^*\n]{2,15}\*\*[：:]",
        "避免每条要点都用'**关键词**：解释'的机器模板，合并为自然段落或普通列表",
    ),
    (
        "P26", "廉价悬念短句", 5, "medium", 1,
        r"(?:^|\n)\s*(?:结果很意外|但问题来了|真相并非如此|事情并没有这么简单)[。！!]",
        "删掉刻意制造戏剧感的单句成段，直接衔接具体原因",
    ),
    (
        "P27", "公式化挑战与展望", 6, "medium", 1,
        r"(?:尽管[^，。；\n]{2,15}面临(?:诸多|一些)挑战|尽管取得了一定成绩，?但仍面临)",
        "跳过套路转折，直接写当前具体卡点和下一步计划",
    ),
    (
        "P28", "中文正文英文直引号", 3, "medium", 2,
        r"[\u4e00-\u9fff]\"[^\n\"]{1,20}\"",
        "中文正文统一用中文弯引号“”，避免混入英文直引号",
    ),
    (
        "P29", "句内工整动宾对仗", 5, "medium", 1,
        r"(?:提高|提升|降低|减少|优化|改善|保障|确保|明确|细化|加强|强化|完善|规范|推进|促进)[\u4e00-\u9fff]{2}[、，](?:提高|提升|降低|减少|优化|改善|保障|确保|明确|细化|加强|强化|完善|规范|推进|促进)[\u4e00-\u9fff]{2}",
        "拆开公关稿式的四字对仗（如把'提高效率、降低成本'改成'跑得更快，也省了人力'）",
    ),
]

NATURAL_CONNECTORS = [
    "不过", "其实", "另外", "目前", "具体来说", "说白了",
    "但问题是", "顺带一提", "核心是", "主要是", "先说结论", "整体来看",
]

COLLOQUIAL_MARKERS = [
    "大概", "基本", "搞定", "一块", "先", "回头", "顺便", "这边", "那边", "稍微", "挺", "蛮",
]

MODALITY_NEGATION_MARKERS = [
    "尚未", "暂不", "无法", "不能", "没有", "未", "可能", "预计", "计划", "仅支持", "只支持",
]


def split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[。！？!?])\s*|\n+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def extract_protected_tokens(text: str) -> Dict[str, List[str]]:
    urls = re.findall(r"https?://[^\s\)\]>\"']+", text)
    numbers = re.findall(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?%?", text)
    code_inline = re.findall(r"`[^`\n]+`", text)
    zh_dates = re.findall(r"(?:\d{1,2}月\d{1,2}[日号]|周[一二三四五六日天]|Q[1-4])", text)
    modality = [m for m in MODALITY_NEGATION_MARKERS if m in text]
    return {
        "urls": sorted(set(urls)),
        "numbers": sorted(set(numbers)),
        "code_inline": sorted(set(code_inline)),
        "zh_dates": sorted(set(zh_dates)),
        "modality_markers": sorted(set(modality)),
    }


def check_structure_rhythm(text: str) -> List[Dict]:
    flags: List[Dict] = []

    raw_paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    prose_paras = [
        p for p in raw_paras
        if not p.startswith("#") and not p.startswith("```") and not re.match(r"^(?:[-*]|\d+\.)\s", p)
    ]
    if len(prose_paras) >= 3:
        for i in range(len(prose_paras) - 2):
            window = [len(re.sub(r"\s+", "", p)) for p in prose_paras[i:i + 3]]
            avg = sum(window) / 3.0
            if min(window) >= 30 and avg > 0 and (max(window) - min(window)) / avg <= 0.15:
                flags.append({
                    "id": "S01",
                    "category": "均匀八股段落结构",
                    "detail": f"连续3个自然段字数高度接近 ({window})，建议合并或拆散其中一段，打破机械对称感",
                })
                break

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    list_runs: List[List[int]] = []
    cur_run: List[int] = []
    for ln in lines:
        m = re.match(r"^(?:[-*]|\d+[.、]|[一二三四五六七八九十]+、)\s*(.+)$", ln)
        if m:
            cur_run.append(len(re.sub(r"\s+", "", m.group(1))))
        else:
            if len(cur_run) >= 3:
                list_runs.append(cur_run)
            cur_run = []
    if len(cur_run) >= 3:
        list_runs.append(cur_run)

    for run in list_runs:
        for i in range(len(run) - 2):
            window = run[i:i + 3]
            avg = sum(window) / 3.0
            if min(window) >= 15 and avg > 0 and (max(window) - min(window)) / avg <= 0.15:
                flags.append({
                    "id": "S02",
                    "category": "对称列表/编号体",
                    "detail": f"连续3条列表项字数高度一致 ({window})，有凑数排比感，建议改成长短错落或合并成段",
                })
                break

    return flags


def pick_few_shot_anchors(sentences: List[str], connectors: List[str], pronouns: List[str]) -> List[str]:
    candidates = []
    for s in sentences:
        if "http://" in s or "https://" in s or "`" in s:
            continue
        if 12 <= len(s) <= 45:
            score = 0
            if any(c in s for c in connectors):
                score += 2
            if any(p in s for p in pronouns):
                score += 1
            candidates.append((score, s))
    candidates.sort(key=lambda x: -x[0])
    return [s for _, s in candidates[:2]]


def profile_text(text: str) -> Dict:
    sentences = split_sentences(text)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    lengths = [len(s) for s in sentences] if sentences else [0]
    avg_len = round(sum(lengths) / max(len(lengths), 1), 1)
    short_ratio = round(sum(1 for l in lengths if l <= 20) / max(len(lengths), 1), 2)
    long_ratio = round(sum(1 for l in lengths if l > 40) / max(len(lengths), 1), 2)

    pronoun_counts = {
        "我": len(re.findall(r"我(?![们])", text)),
        "我们": len(re.findall(r"我们", text)),
        "咱们": len(re.findall(r"咱们", text)),
        "大家": len(re.findall(r"大家", text)),
        "您": len(re.findall(r"您", text)),
        "你": len(re.findall(r"你(?![们])", text)),
    }
    dominant_pronouns = [k for k, v in sorted(pronoun_counts.items(), key=lambda x: -x[1]) if v > 0]

    used_connectors = [c for c in NATURAL_CONNECTORS if c in text]
    used_colloquial = [w for w in COLLOQUIAL_MARKERS if w in text]

    paren_count = len(re.findall(r"[（(][^）)\n]+[）)]", text))
    dash_count = len(re.findall(r"——", text))
    excl_count = len(re.findall(r"[！!]", text))

    anchors = pick_few_shot_anchors(sentences, used_connectors, dominant_pronouns)

    rules = []
    if avg_len <= 22:
        rules.append(f"保持短平快节奏：目标平均句长控制在 {avg_len} 字左右，多用短句。")
    elif avg_len <= 32:
        rules.append(f"保持中等句长节奏：目标平均句长 {avg_len} 字左右，长短句交替。")
    else:
        rules.append(f"作者习惯较长论述句（均长 {avg_len} 字），无需强行拆成碎短句。")

    if dominant_pronouns:
        rules.append(f"人称视角优先使用：{', '.join(dominant_pronouns[:3])}。")
    else:
        rules.append("作者习惯省略主语或直接陈述动作，改写时少用'我们/用户'。")

    if used_connectors:
        rules.append(f"优先复用作者常用的自然过渡词：{', '.join(used_connectors[:5])}。")
    if used_colloquial:
        rules.append(f"可适度保留作者常用的口语词：{', '.join(used_colloquial[:5])}。")
    if paren_count > 0:
        rules.append("作者习惯用括号（）做补充说明，可保留这种写法。")
    if dash_count == 0:
        rules.append("作者几乎不用破折号（——），改写时避免使用破折号。")
    if excl_count == 0:
        rules.append("作者行文克制不用感叹号，改写时全部用句号收尾。")
    if anchors:
        rules.append("改写时先模仿 few_shot_anchors 中的原声例句语感（仅学句式，严禁抄写内容）。")

    return {
        "char_count": len(re.sub(r"\s+", "", text)),
        "paragraph_count": len(paragraphs),
        "sentence_count": len(sentences),
        "avg_sentence_length": avg_len,
        "short_sentence_ratio_le20": short_ratio,
        "long_sentence_ratio_gt40": long_ratio,
        "dominant_pronouns": dominant_pronouns,
        "used_connectors": used_connectors,
        "used_colloquial_markers": used_colloquial,
        "punctuation_habits": {
            "parentheses_used": paren_count,
            "em_dashes_used": dash_count,
            "exclamations_used": excl_count,
        },
        "few_shot_anchors": anchors,
        "rewrite_rules": rules,
    }


def scan_text(text: str) -> Dict:
    lines = text.splitlines()
    hits = []
    raw_score = 0

    for idx, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        for pid, cat, weight, severity, density_limit, pattern, hint in PATTERNS:
            for m in re.finditer(pattern, line):
                hits.append(
                    {
                        "line": idx,
                        "id": pid,
                        "category": cat,
                        "severity": severity,
                        "density_limit": density_limit,
                        "match": m.group(0).strip(),
                        "fix_hint": hint,
                        "context": line.strip()[:120],
                    }
                )
                raw_score += weight

    sentences = split_sentences(text)
    long_sentences = []
    for s in sentences:
        clean_s = re.sub(r"https?://\S+|`[^`]+`", "", s)
        if len(clean_s) > 45:
            long_sentences.append({"length": len(clean_s), "text": clean_s[:100] + ("..." if len(clean_s) > 100 else "")})
            raw_score += 3

    structural_flags = check_structure_rhythm(text)
    raw_score += len(structural_flags) * 8

    char_count = max(len(re.sub(r"\s+", "", text)), 1)
    normalized_score = min(100, round(raw_score * (300 / max(char_count, 150))))
    avg_len = round(sum(len(s) for s in sentences) / max(len(sentences), 1), 1)
    protected = extract_protected_tokens(text)

    return {
        "char_count": char_count,
        "sentence_count": len(sentences),
        "avg_sentence_length": avg_len,
        "ai_score": normalized_score,
        "hit_count": len(hits),
        "long_sentence_count": len(long_sentences),
        "hits": hits,
        "structural_flags": structural_flags,
        "long_sentences": long_sentences[:10],
        "protected_tokens": protected,
    }


def verify_texts(
    orig_text: str,
    new_text: str,
    fail_above: Optional[int] = None,
    profile_data: Optional[Dict] = None,
) -> Dict:
    orig_scan = scan_text(orig_text)
    new_scan = scan_text(new_text)

    orig_prot = orig_scan["protected_tokens"]
    new_prot = new_scan["protected_tokens"]

    missing_urls = [u for u in orig_prot["urls"] if u not in new_prot["urls"]]
    missing_numbers = [n for n in orig_prot["numbers"] if n not in new_prot["numbers"]]
    missing_code = [c for c in orig_prot["code_inline"] if c not in new_prot["code_inline"]]
    missing_dates = [d for d in orig_prot["zh_dates"] if d not in new_prot["zh_dates"]]
    missing_modality = [m for m in orig_prot["modality_markers"] if m not in new_prot["modality_markers"]]

    gate_failures: List[str] = []

    if missing_urls:
        gate_failures.append(f"事实门禁失败：丢失 URL {missing_urls}")
    if missing_numbers:
        gate_failures.append(f"事实门禁失败：丢失数字/百分比 {missing_numbers}")
    if missing_code:
        gate_failures.append(f"事实门禁失败：丢失代码块 {missing_code}")
    if missing_dates:
        gate_failures.append(f"事实门禁失败：丢失日期/周期 {missing_dates}")
    if missing_modality:
        gate_failures.append(f"确定性门禁失败：丢失限定词/否定词 {missing_modality}（严禁将'尚未/可能/计划'改为肯定）")

    high_hits = [h for h in new_scan["hits"] if h["severity"] == "high"]
    if high_hits:
        gate_failures.append(
            f"红线AI腔门禁失败：仍残留 {len(high_hits)} 处红线模式 ({', '.join(h['id'] + ':' + h['match'] for h in high_hits)})"
        )

    med_counts = Counter(h["id"] for h in new_scan["hits"] if h["severity"] == "medium")
    limit_map = {pid: dlim for pid, _, _, _, dlim, _, _ in PATTERNS}
    cat_map = {pid: cat for pid, cat, _, _, _, _, _ in PATTERNS}
    for pid, cnt in med_counts.items():
        if cnt > limit_map.get(pid, 2):
            gate_failures.append(
                f"密度门禁失败：{pid}({cat_map[pid]}) 出现 {cnt} 次，超过上限 {limit_map[pid]}"
            )

    for sf in new_scan["structural_flags"]:
        gate_failures.append(f"结构节奏门禁失败：{sf['id']}({sf['category']}) - {sf['detail']}")

    if fail_above is not None and new_scan["ai_score"] > fail_above:
        gate_failures.append(f"AI分数门禁失败：当前得分 {new_scan['ai_score']} > 阈值 {fail_above}")

    if profile_data:
        habits = profile_data.get("punctuation_habits", {})
        if habits.get("em_dashes_used", 1) == 0 and "——" in new_text:
            gate_failures.append("文风对齐门禁失败：用户样本不用破折号（——），改写稿中出现了破折号")
        if habits.get("exclamations_used", 1) == 0 and re.search(r"[！!]", new_text):
            gate_failures.append("文风对齐门禁失败：用户样本不用感叹号，改写稿中出现了感叹号")

    passed = len(gate_failures) == 0

    return {
        "passed": passed,
        "gate_failures": gate_failures,
        "ai_score_before": orig_scan["ai_score"],
        "ai_score_after": new_scan["ai_score"],
        "score_delta": new_scan["ai_score"] - orig_scan["ai_score"],
        "avg_sentence_len_before": orig_scan["avg_sentence_length"],
        "avg_sentence_len_after": new_scan["avg_sentence_length"],
        "missing_urls": missing_urls,
        "missing_numbers": missing_numbers,
        "missing_code": missing_code,
        "missing_dates": missing_dates,
        "missing_modality": missing_modality,
        "structural_flags": new_scan["structural_flags"],
        "remaining_hits": new_scan["hits"],
    }


def read_input(path_arg: str) -> str:
    if path_arg == "-":
        return sys.stdin.read()
    return Path(path_arg).read_text(encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Chinese AI-flavor linter, profiler & engineering gate verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prof = sub.add_parser("profile", help="Extract personal writing style fingerprint from user sample")
    p_prof.add_argument("input", help="Sample file path or '-' for stdin")
    p_prof.add_argument("--out", help="Optional path to save profile JSON")

    p_scan = sub.add_parser("scan", help="Scan text for AI patterns and structural rhythm")
    p_scan.add_argument("input", help="File path or '-' for stdin")

    p_ver = sub.add_parser("verify", help="Verify rewritten text against original and enforce engineering gates")
    p_ver.add_argument("orig", help="Original file path")
    p_ver.add_argument("new", help="Rewritten file path")
    p_ver.add_argument("--fail-above", type=int, default=15, help="Fail if AI score exceeds threshold (default: 15)")
    p_ver.add_argument("--profile", help="Optional path to user style profile JSON")

    args = parser.parse_args()
    if args.cmd == "profile":
        text = read_input(args.input)
        res = profile_text(text)
        out_json = json.dumps(res, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).write_text(out_json, encoding="utf-8")
        print(out_json)
    elif args.cmd == "scan":
        text = read_input(args.input)
        res = scan_text(text)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.cmd == "verify":
        orig_text = read_input(args.orig)
        new_text = read_input(args.new)
        profile_data = None
        if args.profile:
            profile_data = json.loads(Path(args.profile).read_text(encoding="utf-8"))
        res = verify_texts(orig_text, new_text, fail_above=args.fail_above, profile_data=profile_data)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if not res["passed"]:
            sys.exit(1)


if __name__ == "__main__":
    main()
