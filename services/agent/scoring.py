"""
置信度评分模块

基于证据强度计算验证结果的置信度
"""
from enum import Enum
from typing import Dict, Any, List, Optional


class ConfidenceLevel(Enum):
    """置信度等级"""
    VERY_HIGH = 0.95  # 确认漏洞 + 完整数据流 + 无过滤
    HIGH = 0.85       # 确认漏洞 + 完整数据流
    MEDIUM = 0.70     # 部分证据
    LOW = 0.50        # 证据不足
    VERY_LOW = 0.30   # 高度不确定


class Verdict(Enum):
    """验证结果"""
    CONFIRMED = "confirmed"
    FALSE_POSITIVE = "false_positive"
    UNCERTAIN = "uncertain"


# ============================================================================
# 置信度计算
# ============================================================================

def calculate_confidence(
    verdict: str,
    dataflow_complete: bool = False,
    sanitizer_found: bool = False,
    sanitizer_effective: bool = False,
    evidence_quality: str = "medium",
    source_confirmed: bool = False,
    sink_confirmed: bool = False,
) -> float:
    """
    计算验证结果的置信度

    Args:
        verdict: 验证结果 (confirmed/false_positive/uncertain)
        dataflow_complete: 数据流是否完整追踪
        sanitizer_found: 是否发现过滤器
        sanitizer_effective: 过滤器是否有效
        evidence_quality: 证据质量 (high/medium/low)
        source_confirmed: 污点来源是否确认
        sink_confirmed: 危险函数是否确认

    Returns:
        置信度 (0.0-1.0)
    """
    score = 0.5

    # 基础分数
    if verdict == Verdict.CONFIRMED.value:
        score = 0.6
    elif verdict == Verdict.FALSE_POSITIVE.value:
        score = 0.6
    else:  # uncertain
        score = 0.3

    # 数据流完整性加分
    if dataflow_complete:
        score += 0.15
    elif source_confirmed and sink_confirmed:
        score += 0.10  # source 和 sink 都确认，部分加分

    # 污点来源和危险函数确认
    if source_confirmed:
        score += 0.05
    if sink_confirmed:
        score += 0.05

    # 过滤器调整
    if sanitizer_found:
        if verdict == Verdict.CONFIRMED.value:
            if sanitizer_effective:
                score -= 0.35  # 发现有效过滤器，大幅降低确认置信度
            else:
                score -= 0.15  # 发现无效过滤器，小幅降低
        elif verdict == Verdict.FALSE_POSITIVE.value:
            if sanitizer_effective:
                score += 0.25  # 发现有效过滤器，提高误报置信度
            else:
                score += 0.10  # 发现无效过滤器，小幅提高
    else:
        # 没有发现过滤器
        if verdict == Verdict.CONFIRMED.value:
            score += 0.10  # 确认漏洞且无过滤器，提高置信度

    # 证据质量调整
    quality_multipliers = {
        "high": 0.10,
        "medium": 0.0,
        "low": -0.10,
        "very_low": -0.20,
    }
    score += quality_multipliers.get(evidence_quality, 0.0)

    return max(0.0, min(1.0, round(score, 2)))


def get_confidence_level(confidence: float) -> str:
    """
    获取置信度等级

    Args:
        confidence: 置信度值 (0.0-1.0)

    Returns:
        置信度等级字符串
    """
    if confidence >= 0.90:
        return "very_high"
    elif confidence >= 0.75:
        return "high"
    elif confidence >= 0.60:
        return "medium"
    elif confidence >= 0.40:
        return "low"
    else:
        return "very_low"


def get_confidence_description(confidence: float) -> str:
    """
    获取置信度描述

    Args:
        confidence: 置信度值 (0.0-1.0)

    Returns:
        置信度描述字符串
    """
    level = get_confidence_level(confidence)
    descriptions = {
        "very_high": "非常高 - 证据确凿，几乎可以确定",
        "high": "高 - 证据充分，很可能正确",
        "medium": "中等 - 有一定证据支持",
        "low": "低 - 证据不足",
        "very_low": "非常低 - 高度不确定，需要更多信息",
    }
    return descriptions.get(level, "未知")


# ============================================================================
# 验证结果评分
# ============================================================================

def score_verification_result(
    verification_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    对验证结果进行评分

    Args:
        verification_result: 验证结果，包含：
            - verdict: 验证结果
            - dataflow_path: 数据流路径
            - sanitizer_found: 过滤器信息
            - reasoning: 推理过程

    Returns:
        包含置信度的结果
    """
    verdict = verification_result.get("verdict", "uncertain")
    dataflow = verification_result.get("dataflow_path", [])
    sanitizer = verification_result.get("sanitizer_found")

    # 评估数据流完整性
    dataflow_complete = len(dataflow) >= 2  # 至少有 source 和 sink
    # source 关键字（中英文）- 扩展以支持更多关键词
    source_keywords = ["source", "污点", "来源", "输入", "input", "参数", "param", "获取", "get", "request", "从"]
    source_confirmed = any(
        any(kw in step.get("description", "").lower() for kw in source_keywords)
        for step in dataflow
    )

    # sink 关键字（中英文）
    sink_keywords = ["sink", "execute", "执行", "query", "查询", "命令", "command", "输出", "output", "渲染", "render"]
    sink_confirmed = any(
        any(kw in step.get("description", "").lower() for kw in sink_keywords)
        for step in dataflow
    )

    # 评估过滤器
    sanitizer_found = sanitizer is not None
    sanitizer_effective = False
    if sanitizer_found:
        # 检查过滤器是否有效
        effective_keywords = ["int(", "isdigit", "escape", "sanitize", "prepare", "bind"]
        sanitizer_info = str(sanitizer).lower()
        sanitizer_effective = any(kw in sanitizer_info for kw in effective_keywords)

    # 评估证据质量
    evidence_quality = "medium"
    reasoning = verification_result.get("reasoning", "")
    if reasoning:
        if len(reasoning) > 200 and "数据流" in reasoning:
            evidence_quality = "high"
        elif len(reasoning) < 50:
            evidence_quality = "low"

    # 计算置信度
    confidence = calculate_confidence(
        verdict=verdict,
        dataflow_complete=dataflow_complete,
        sanitizer_found=sanitizer_found,
        sanitizer_effective=sanitizer_effective,
        evidence_quality=evidence_quality,
        source_confirmed=source_confirmed,
        sink_confirmed=sink_confirmed,
    )

    # 更新结果
    verification_result["confidence"] = confidence
    verification_result["confidence_level"] = get_confidence_level(confidence)
    verification_result["confidence_description"] = get_confidence_description(confidence)

    return verification_result


# ============================================================================
# 批量评分
# ============================================================================

def score_batch_results(
    results: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    对批量验证结果进行评分

    Args:
        results: 验证结果列表

    Returns:
        评分汇总
    """
    scored_results = []
    confidence_distribution = {
        "very_high": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "very_low": 0,
    }

    for result in results:
        scored = score_verification_result(result)
        scored_results.append(scored)
        level = scored.get("confidence_level", "unknown")
        if level in confidence_distribution:
            confidence_distribution[level] += 1

    # 计算统计
    confirmed = [r for r in scored_results if r.get("verdict") == "confirmed"]
    false_positives = [r for r in scored_results if r.get("verdict") == "false_positive"]
    uncertain = [r for r in scored_results if r.get("verdict") == "uncertain"]

    # 计算平均置信度
    avg_confidence = sum(r.get("confidence", 0.5) for r in scored_results) / len(scored_results) if scored_results else 0.0

    return {
        "results": scored_results,
        "statistics": {
            "total": len(scored_results),
            "confirmed": len(confirmed),
            "false_positives": len(false_positives),
            "uncertain": len(uncertain),
            "average_confidence": round(avg_confidence, 3),
        },
        "confidence_distribution": confidence_distribution,
    }


# ============================================================================
# 证据质量评估
# ============================================================================

def evaluate_evidence_quality(
    dataflow_path: List[Dict[str, Any]],
    reasoning: str,
    code_snippet: Optional[str] = None,
) -> str:
    """
    评估证据质量

    Args:
        dataflow_path: 数据流路径
        reasoning: 推理过程
        code_snippet: 代码片段

    Returns:
        证据质量等级
    """
    score = 0

    # 数据流完整性评分
    if len(dataflow_path) >= 3:
        score += 2
    elif len(dataflow_path) >= 2:
        score += 1

    # 推理质量评分
    if reasoning:
        if len(reasoning) > 300:
            score += 2
        elif len(reasoning) > 100:
            score += 1

        # 检查关键信息
        if "source" in reasoning.lower():
            score += 1
        if "sink" in reasoning.lower() or "execute" in reasoning.lower():
            score += 1
        if "sanitizer" in reasoning.lower() or "filter" in reasoning.lower() or "escape" in reasoning.lower():
            score += 1

    # 代码片段评分
    if code_snippet:
        if len(code_snippet) > 100:
            score += 1

    # 转换为等级
    if score >= 6:
        return "high"
    elif score >= 4:
        return "medium"
    elif score >= 2:
        return "low"
    else:
        return "very_low"


# ============================================================================
# 漏洞严重程度评估
# ============================================================================

def assess_severity(
    vuln_type: str,
    confidence: float,
    has_exploit: bool = False,
    has_poc: bool = False,
) -> str:
    """
    评估漏洞严重程度

    Args:
        vuln_type: 漏洞类型
        confidence: 置信度
        has_exploit: 是否有已知利用代码
        has_poc: 是否有概念验证代码

    Returns:
        严重程度 (critical/high/medium/low)
    """
    # 基础严重程度映射
    base_severity = {
        "sql_injection": "critical",
        "command_injection": "critical",
        "code_injection": "critical",
        "xss": "high",
        "path_traversal": "high",
        "ssrf": "high",
        "auth_bypass": "critical",
        "session_fixation": "medium",
        "privilege_escalation": "high",
    }

    severity = base_severity.get(vuln_type, "medium")

    # 根据置信度调整
    if confidence < 0.5 and severity == "critical":
        severity = "high"
    elif confidence < 0.3 and severity in ["critical", "high"]:
        severity = "medium"

    # 根据利用情况调整
    if has_exploit or has_poc:
        # 有利用代码的，保持或提高严重程度
        if severity == "medium":
            severity = "high"

    return severity


__all__ = [
    # 枚举
    "ConfidenceLevel",
    "Verdict",
    # 置信度计算
    "calculate_confidence",
    "get_confidence_level",
    "get_confidence_description",
    # 验证结果评分
    "score_verification_result",
    "score_batch_results",
    # 证据质量评估
    "evaluate_evidence_quality",
    # 严重程度评估
    "assess_severity",
]