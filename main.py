
# ============================================================
# NEAI ASTRA 9.8 FIXED INTELLIGENCE
# PART 1 — GUARANTEED RESPONSE CORE
# ============================================================

import asyncio
import logging
import traceback

ASTRA98_LOGGER = logging.getLogger("NEAI.ASTRA.9.8")


async def astra98_safe_reply(message, text, **kwargs):
    """Отправляет отдельное сообщение, не полагаясь на edit_text."""
    try:
        return await message.reply_text(
            str(text)[:3900],
            **kwargs
        )
    except Exception:
        ASTRA98_LOGGER.exception("Telegram reply failed")
        return None


async def astra98_safe_edit(status_message, text):
    """Редактирование статуса — только дополнительная функция."""
    if status_message is None:
        return False

    try:
        await status_message.edit_text(str(text)[:3900])
        return True
    except Exception:
        ASTRA98_LOGGER.exception("Status edit failed")
        return False


def astra98_normalize_report(report):
    """Нормализует результат исследовательского ядра."""
    if isinstance(report, dict):
        return report

    if report is None:
        return {
            "status": "no_sources",
            "sources": [],
            "message": "Ядро не вернуло результат."
        }

    try:
        converted = dict(report)
        return converted
    except Exception:
        return {
            "status": "error",
            "sources": [],
            "message": "Неизвестный формат результата."
        }


async def astra98_deliver_result(message, report, query):
    """Независимая доставка результата пользователю."""

    report = astra98_normalize_report(report)

    status = str(report.get("status", "unknown")).lower()
    sources = report.get("sources") or []

    if not isinstance(sources, list):
        sources = []

    if status in ("completed", "partial") and sources:

        try:
            summary = ASTRA_REPORTER.final_report(report)
        except Exception:
            ASTRA98_LOGGER.exception("Report formatting failed")
            summary = (
                f"Запрос: {query}\n"
                f"Статус: {status}\n"
                f"Материалов: {len(sources)}"
            )

        sent = await astra98_safe_reply(
            message,
            "✦ NEAI ASTRA 9.8\n\n" + str(summary),
            disable_web_page_preview=True
        )

        if sent is None:
            return False

        for index, source in enumerate(sources[:25], 1):
            try:
                source_text = ASTRA_REPORTER.source_report(
                    source, index
                )
                await message.reply_text(
                    str(source_text)[:3900],
                    disable_web_page_preview=True
                )
            except Exception:
                ASTRA98_LOGGER.exception(
                    "Source delivery failed: %s", index
                )

        return True

    if status == "no_sources" or not sources:
        await astra98_safe_reply(
            message,
            "⚠️ NEAI ASTRA 9.8\n\n"
            "Источники не вернули пригодные материалы.\n"
            "Это не означает, что информации не существует.\n\n"
            "Проверь /providercheck и /engine."
        )
        return True

    detail = report.get(
        "message",
        "Исследование не завершилось."
    )

    await astra98_safe_reply(
        message,
        "⚠️ NEAI ASTRA 9.8\n\n"
        f"Статус: {status}\n"
        f"{str(detail)[:2500]}"
    )

    return True


ASTRA98_LOGGER.info(
    "RESPONSE CORE 9.8 loaded"
)

# ============================================================
# END PART 1
# ============================================================

# ============================================================
# NEAI ASTRA 9.8 — PART 2/8
# SEARCH ENGINE: PARALLEL PROVIDER FAN-OUT
# ============================================================

import asyncio
import logging
import time
from urllib.parse import urlparse

ASTRA98_SEARCH_LOG = logging.getLogger("NEAI.ASTRA98.SEARCH")


def astra98_get_providers():
    """Получает провайдеры из существующего ядра ASTRA 9.7."""
    registry = globals().get("ASTRA_PROVIDERS")

    if registry is None:
        ASTRA98_SEARCH_LOG.error("ASTRA_PROVIDERS is unavailable")
        return []

    providers = getattr(registry, "providers", [])

    if isinstance(providers, dict):
        providers = list(providers.values())

    if not isinstance(providers, (list, tuple, set)):
        try:
            providers = list(providers)
        except Exception:
            return []

    return [
        provider for provider in providers
        if provider is not None
        and getattr(provider, "enabled", True)
    ]


def astra98_extract_results(data):
    """Приводит ответы разных провайдеров к единому списку."""
    if data is None:
        return []

    if isinstance(data, dict):
        for key in ("results", "items", "data", "web_results"):
            value = data.get(key)
            if isinstance(value, (list, tuple)):
                return list(value)

        if any(key in data for key in ("url", "link", "title")):
            return [data]

        return []

    if isinstance(data, (list, tuple, set)):
        return list(data)

    return []


def astra98_result_value(result, *keys):
    """Безопасно получает поле из словаря или объекта."""
    for key in keys:
        if isinstance(result, dict):
            value = result.get(key)
        else:
            value = getattr(result, key, None)

        if value is not None and str(value).strip():
            return str(value).strip()

    return ""


def astra98_result_fingerprint(result):
    """Ключ для удаления повторяющихся результатов."""
    url = astra98_result_value(result, "url", "link")
    title = astra98_result_value(result, "title", "name")
    snippet = astra98_result_value(
        result, "snippet", "description", "content"
    )

    if url:
        parsed = urlparse(url.lower())
        normalized_url = (
            parsed.netloc + parsed.path
        ).rstrip("/")

        if normalized_url:
            return "url:" + normalized_url

    if title:
        return "title:" + " ".join(title.lower().split())

    if snippet:
        return "text:" + " ".join(snippet.lower().split())[:250]

    return ""


def astra98_deduplicate_results(results):
    """Удаляет дубликаты, сохраняя порядок поступления."""
    output = []
    seen = set()

    for result in results:
        fingerprint = astra98_result_fingerprint(result)

        if not fingerprint:
            output.append(result)
            continue

        if fingerprint in seen:
            continue

        seen.add(fingerprint)
        output.append(result)

    return output


async def astra98_call_provider(provider, query, semaphore):
    """Изолированный запрос к одному провайдеру."""
    name = getattr(
        provider,
        "name",
        provider.__class__.__name__
    )

    timeout = float(
        getattr(
            globals().get("AstraConfig"),
            "QUICK_PROVIDER_TIMEOUT",
            12
        )
    )

    started = time.monotonic()

    try:
        async with semaphore:
            import aiohttp

            async with aiohttp.ClientSession() as session:
                response = await asyncio.wait_for(
                    provider.search(session, query),
                    timeout=timeout
                )

        results = astra98_extract_results(response)

        ASTRA98_SEARCH_LOG.info(
            "Provider %s returned %s results in %.2fs",
            name,
            len(results),
            time.monotonic() - started
        )

        return {
            "provider": name,
            "ok": True,
            "results": results,
            "error": None
        }

    except asyncio.TimeoutError:
        error = "provider timeout"

    except asyncio.CancelledError:
        raise

    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"

    ASTRA98_SEARCH_LOG.warning(
        "Provider %s failed: %s",
        name,
        error
    )

    return {
        "provider": name,
        "ok": False,
        "results": [],
        "error": error
    }


async def astra98_search_fanout(query, providers=None):
    """
    Запускает независимый поиск по всем доступным провайдерам.

    Возвращает результаты даже тогда, когда часть провайдеров
    завершилась ошибкой или по тайм-ауту.
    """
    query = str(query or "").strip()

    if not query:
        return {
            "status": "error",
            "results": [],
            "providers_total": 0,
            "providers_success": 0,
            "providers_failed": 0,
            "errors": ["empty query"]
        }

    providers = list(
        providers if providers is not None
        else astra98_get_providers()
    )

    if not providers:
        ASTRA98_SEARCH_LOG.error("No enabled search providers")

        return {
            "status": "no_sources",
            "results": [],
            "providers_total": 0,
            "providers_success": 0,
            "providers_failed": 0,
            "errors": ["no enabled providers"]
        }

    config = globals().get("AstraConfig")

    concurrency = int(
        getattr(config, "QUICK_PROVIDER_CONCURRENCY", 8)
    )
    concurrency = max(1, min(concurrency, 30))

    semaphore = asyncio.Semaphore(concurrency)

    tasks = [
        astra98_call_provider(provider, query, semaphore)
        for provider in providers
    ]

    # Ошибка одного провайдера не отменяет остальные запросы.
    raw_responses = await asyncio.gather(
        *tasks,
        return_exceptions=True
    )

    provider_responses = []

    for index, response in enumerate(raw_responses):
        if isinstance(response, BaseException):
            provider_responses.append({
                "provider": f"provider_{index}",
                "ok": False,
                "results": [],
                "error": str(response)
            })
        else:
            provider_responses.append(response)

    all_results = []

    for response in provider_responses:
        for result in response.get("results", []):
            if isinstance(result, (dict, str)):
                all_results.append(result)
            elif result is not None:
                all_results.append(result)

    unique_results = astra98_deduplicate_results(all_results)

    # Ограничиваем объём, используя лимит из конфигурации.
    max_results = int(
        getattr(config, "MAX_SEARCH_RESULTS", 100)
    )
    max_results = max(1, min(max_results, 1000))

    unique_results = unique_results[:max_results]

    successful = sum(
        1 for item in provider_responses
        if item.get("ok")
    )

    failed = len(provider_responses) - successful

    errors = [
        f"{item['provider']}: {item['error']}"
        for item in provider_responses
        if item.get("error")
    ]

    if unique_results and failed == 0:
        status = "completed"
    elif unique_results:
        status = "partial"
    elif successful:
        status = "empty"
    else:
        status = "no_sources"

    # Сохраняем частичный результат в существующее ядро.
    search_engine = globals().get("ASTRA_SEARCH")

    if search_engine is not None:
        try:
            search_engine.last_results = unique_results
        except Exception:
            ASTRA98_SEARCH_LOG.exception(
                "Could not update ASTRA_SEARCH.last_results"
            )

    ASTRA98_SEARCH_LOG.info(
        "Search finished: status=%s, results=%s, providers=%s/%s",
        status,
        len(unique_results),
        successful,
        len(providers)
    )

    return {
        "status": status,
        "query": query,
        "results": unique_results,
        "providers_total": len(providers),
        "providers_success": successful,
        "providers_failed": failed,
        "errors": errors,
        "provider_details": provider_responses
    }


ASTRA98_SEARCH_LOG.info("SEARCH ENGINE 9.8 loaded")

# ============================================================
# NEAI ASTRA 9.8 — PART 3/8
# PROVIDER RECOVERY & RESILIENCE ENGINE
# ============================================================

import asyncio
import logging
import time
import random
from collections import defaultdict

ASTRA98_RECOVERY_LOG = logging.getLogger(
    "NEAI.ASTRA98.RECOVERY"
)

ASTRA98_PROVIDER_STATS = defaultdict(lambda: {
    "attempts": 0,
    "success": 0,
    "failures": 0,
    "timeouts": 0,
    "last_success": None,
    "last_failure": None,
    "last_error": None,
    "average_latency": 0.0,
    "consecutive_failures": 0
})


def astra98_update_provider_stats(
    provider_name,
    success,
    latency=0.0,
    error=None,
    timeout=False
):
    """Обновляет статистику конкретного провайдера."""
    stats = ASTRA98_PROVIDER_STATS[provider_name]

    stats["attempts"] += 1

    if success:
        stats["success"] += 1
        stats["last_success"] = time.time()
        stats["consecutive_failures"] = 0

        old_avg = stats["average_latency"]
        count = stats["success"]

        stats["average_latency"] = (
            old_avg + (latency - old_avg) / count
        )
    else:
        stats["failures"] += 1
        stats["last_failure"] = time.time()
        stats["last_error"] = str(error or "unknown error")
        stats["consecutive_failures"] += 1

        if timeout:
            stats["timeouts"] += 1


def astra98_provider_health(provider_name):
    """Оценивает состояние провайдера по истории запросов."""
    stats = ASTRA98_PROVIDER_STATS[provider_name]

    attempts = stats["attempts"]

    if attempts == 0:
        return {
            "status": "unknown",
            "success_rate": 0.0,
            "consecutive_failures": 0
        }

    success_rate = (
        stats["success"] / attempts
    ) * 100

    if stats["consecutive_failures"] >= 5:
        status = "critical"
    elif stats["consecutive_failures"] >= 3:
        status = "degraded"
    elif success_rate >= 80:
        status = "healthy"
    else:
        status = "unstable"

    return {
        "status": status,
        "success_rate": round(success_rate, 2),
        "consecutive_failures": stats["consecutive_failures"],
        "average_latency": round(
            stats["average_latency"], 3
        )
    }


def astra98_build_fallback_queries(query):
    """
    Создаёт несколько безопасных вариантов формулировки.
    Не меняет смысл исходного запроса.
    """
    query = " ".join(str(query or "").split())

    if not query:
        return []

    candidates = [
        query,
        f'"{query}"',
        f"{query} information",
        f"{query} official",
        f"{query} documentation",
    ]

    output = []
    seen = set()

    for item in candidates:
        normalized = item.lower().strip()

        if normalized and normalized not in seen:
            seen.add(normalized)
            output.append(item)

    return output[:5]


async def astra98_retry_provider(
    provider,
    query,
    max_attempts=3,
    base_delay=1.0
):
    """
    Повторяет запрос к одному источнику.
    Использует отдельную сессию для каждой попытки.
    """
    import aiohttp

    name = getattr(
        provider,
        "name",
        provider.__class__.__name__
    )

    timeout_seconds = float(
        getattr(
            globals().get("AstraConfig"),
            "QUICK_PROVIDER_TIMEOUT",
            12
        )
    )

    max_attempts = max(1, min(int(max_attempts), 4))

    last_error = None

    for attempt in range(1, max_attempts + 1):
        started = time.monotonic()

        try:
            async with aiohttp.ClientSession() as session:
                result = await asyncio.wait_for(
                    provider.search(session, query),
                    timeout=timeout_seconds
                )

            latency = time.monotonic() - started

            results = astra98_extract_results(result)

            astra98_update_provider_stats(
                name,
                success=True,
                latency=latency
            )

            return {
                "ok": True,
                "provider": name,
                "attempt": attempt,
                "results": results,
                "error": None
            }

        except asyncio.CancelledError:
            raise

        except asyncio.TimeoutError:
            last_error = "timeout"

            astra98_update_provider_stats(
                name,
                success=False,
                latency=time.monotonic() - started,
                error=last_error,
                timeout=True
            )

        except Exception as exc:
            last_error = (
                f"{type(exc).__name__}: {exc}"
            )

            astra98_update_provider_stats(
                name,
                success=False,
                latency=time.monotonic() - started,
                error=last_error
            )

        ASTRA98_RECOVERY_LOG.warning(
            "%s attempt %s/%s failed: %s",
            name,
            attempt,
            max_attempts,
            last_error
        )

        if attempt < max_attempts:
            delay = min(
                base_delay * (2 ** (attempt - 1)),
                8.0
            )

            delay += random.uniform(0, 0.25)

            await asyncio.sleep(delay)

    return {
        "ok": False,
        "provider": name,
        "attempt": max_attempts,
        "results": [],
        "error": last_error
    }


async def astra98_recover_search(
    query,
    providers=None,
    max_attempts=2
):
    """
    Многоуровневый поиск:
    1. Основной запрос по всем источникам.
    2. Повтор проблемных источников.
    3. Резервные формулировки при недостатке результатов.
    4. Объединение и дедупликация.
    """
    query = str(query or "").strip()

    if not query:
        return {
            "status": "error",
            "results": [],
            "errors": ["empty query"]
        }

    providers = list(
        providers if providers is not None
        else astra98_get_providers()
    )

    if not providers:
        return {
            "status": "no_sources",
            "results": [],
            "errors": ["no enabled providers"]
        }

    all_results = []
    errors = []
    provider_results = {}

    # Уровень 1: основной параллельный поиск.
    primary = await astra98_search_fanout(
        query,
        providers=providers
    )

    all_results.extend(primary.get("results", []))
    errors.extend(primary.get("errors", []))

    for item in primary.get("provider_details", []):
        provider_results[item.get("provider")] = item

    # Уровень 2: повтор источников, которые не ответили.
    failed_providers = []

    for provider in providers:
        name = getattr(
            provider,
            "name",
            provider.__class__.__name__
        )

        previous = provider_results.get(name)

        if previous is None or not previous.get("ok"):
            failed_providers.append(provider)

    if failed_providers:
        retry_tasks = [
            astra98_retry_provider(
                provider,
                query,
                max_attempts=max_attempts
            )
            for provider in failed_providers
        ]

        retry_responses = await asyncio.gather(
            *retry_tasks,
            return_exceptions=True
        )

        for response in retry_responses:
            if isinstance(response, BaseException):
                errors.append(str(response))
                continue

            all_results.extend(
                response.get("results", [])
            )

            if not response.get("ok"):
                errors.append(
                    f"{response.get('provider')}: "
                    f"{response.get('error')}"
                )

    # Уровень 3: резервные формулировки.
    unique_results = astra98_deduplicate_results(
        all_results
    )

    if len(unique_results) < 3:
        fallback_queries = (
            astra98_build_fallback_queries(query)[1:]
        )

        for fallback_query in fallback_queries:
            fallback = await astra98_search_fanout(
                fallback_query,
                providers=providers
            )

            all_results.extend(
                fallback.get("results", [])
            )

            unique_results = astra98_deduplicate_results(
                all_results
            )

            if len(unique_results) >= 10:
                break

    config = globals().get("AstraConfig")

    max_results = int(
        getattr(config, "MAX_SEARCH_RESULTS", 100)
    )

    unique_results = unique_results[
        :max(1, min(max_results, 1000))
    ]

    status = (
        "completed" if unique_results and not errors
        else "partial" if unique_results
        else "no_sources"
    )

    search_engine = globals().get("ASTRA_SEARCH")

    if search_engine is not None:
        try:
            search_engine.last_results = unique_results
        except Exception:
            ASTRA98_RECOVERY_LOG.exception(
                "Could not save recovered results"
            )

    return {
        "status": status,
        "query": query,
        "results": unique_results,
        "result_count": len(unique_results),
        "providers_total": len(providers),
        "providers_retried": len(failed_providers),
        "errors": errors,
        "provider_health": {
            name: astra98_provider_health(name)
            for name in ASTRA98_PROVIDER_STATS
        }
    }


def astra98_get_recovery_diagnostics():
    """Возвращает диагностическую информацию по источникам."""
    report = {}

    for name in list(ASTRA98_PROVIDER_STATS.keys()):
        report[name] = {
            "stats": dict(ASTRA98_PROVIDER_STATS[name]),
            "health": astra98_provider_health(name)
        }

    return {
        "engine": "NEAI ASTRA 9.8",
        "module": "PROVIDER RECOVERY",
        "providers_tracked": len(report),
        "providers": report
    }


ASTRA98_RECOVERY_LOG.info(
    "PROVIDER RECOVERY 9.8 loaded"
)

# ============================================================
# NEAI ASTRA 9.8 — PART 4/8
# SOURCE INTELLIGENCE ENGINE
# ============================================================

import re
import math
import logging
import time
from urllib.parse import urlparse
from collections import defaultdict

ASTRA98_SOURCE_LOG = logging.getLogger(
    "NEAI.ASTRA98.SOURCE_INTELLIGENCE"
)

# Базовые категории доменов.
# Это эвристика, а не гарантия достоверности.
ASTRA98_DOMAIN_CATEGORIES = {
    "government": (
        ".gov", ".gov.uk", ".gov.de",
        ".europa.eu", ".gouv.fr"
    ),
    "academic": (
        ".edu", ".ac.uk", ".edu.de"
    ),
    "scientific": (
        "nature.com", "science.org",
        "pubmed.ncbi.nlm.nih.gov",
        "arxiv.org", "doi.org"
    ),
    "reference": (
        "britannica.com", "wikipedia.org"
    ),
    "news": (
        "reuters.com", "apnews.com",
        "bbc.com", "dw.com"
    )
}


def astra98_get_domain(url):
    """Извлекает нормализованный домен."""
    try:
        hostname = urlparse(
            str(url).strip()
        ).hostname

        if not hostname:
            return ""

        return hostname.lower().removeprefix("www.")

    except Exception:
        return ""


def astra98_domain_category(domain):
    """Определяет примерный тип источника."""
    domain = str(domain or "").lower()

    for category, patterns in (
        ASTRA98_DOMAIN_CATEGORIES.items()
    ):
        for pattern in patterns:
            if (
                domain.endswith(pattern)
                or domain == pattern
                or domain.endswith("." + pattern)
            ):
                return category

    return "general"


def astra98_extract_source_metadata(result):
    """Нормализует метаданные публикации."""
    url = astra98_result_value(
        result, "url", "link", "source_url"
    )

    title = astra98_result_value(
        result, "title", "name"
    )

    snippet = astra98_result_value(
        result,
        "snippet",
        "description",
        "content",
        "text"
    )

    published = astra98_result_value(
        result,
        "published",
        "published_at",
        "date",
        "timestamp"
    )

    domain = astra98_get_domain(url)

    return {
        "url": url,
        "domain": domain,
        "title": title,
        "snippet": snippet,
        "published": published,
        "category": astra98_domain_category(domain)
    }


def astra98_parse_date(value):
    """Пытается преобразовать дату в Unix timestamp."""
    if value is None:
        return None

    try:
        if isinstance(value, (int, float)):
            number = float(value)

            if number > 10**12:
                number /= 1000

            if number > 0:
                return number
    except Exception:
        pass

    value = str(value).strip()

    if not value:
        return None

    from datetime import datetime, timezone

    formats = (
        "%Y-%m-%d",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%d.%m.%Y",
        "%d/%m/%Y"
    )

    for fmt in formats:
        try:
            parsed = datetime.strptime(value[:19], fmt)
            return parsed.replace(
                tzinfo=timezone.utc
            ).timestamp()
        except Exception:
            continue

    return None


def astra98_freshness_score(published):
    """
    Оценивает свежесть публикации.
    Отсутствие даты не считается доказательством устаревания.
    """
    timestamp = astra98_parse_date(published)

    if timestamp is None:
        return {
            "score": 50,
            "known": False,
            "age_days": None
        }

    age_days = max(
        0,
        (time.time() - timestamp) / 86400
    )

    if age_days <= 7:
        score = 100
    elif age_days <= 30:
        score = 95
    elif age_days <= 90:
        score = 85
    elif age_days <= 365:
        score = 70
    elif age_days <= 1095:
        score = 50
    else:
        score = 30

    return {
        "score": score,
        "known": True,
        "age_days": round(age_days, 1)
    }


def astra98_source_quality_score(metadata):
    """
    Эвристическая оценка источника.
    Не является автоматической проверкой истинности.
    """
    category = metadata.get("category", "general")

    base_scores = {
        "government": 90,
        "academic": 85,
        "scientific": 90,
        "news": 75,
        "reference": 65,
        "general": 50
    }

    score = base_scores.get(category, 50)

    if metadata.get("url", "").startswith("https://"):
        score += 3

    if metadata.get("title"):
        score += 2

    if metadata.get("snippet"):
        score += 3

    if not metadata.get("domain"):
        score -= 15

    freshness = astra98_freshness_score(
        metadata.get("published")
    )

    # Качество и свежесть храним отдельно.
    return {
        "quality": max(0, min(100, score)),
        "freshness": freshness
    }


def astra98_tokenize(text):
    """Простая нормализация текста для сравнения."""
    text = str(text or "").lower()

    tokens = re.findall(
        r"[a-zа-яё0-9]{3,}",
        text,
        flags=re.IGNORECASE
    )

    stopwords = {
        "the", "and", "for", "with", "that",
        "this", "from", "have", "was", "were",
        "это", "как", "для", "или", "что",
        "при", "его", "она", "они", "были",
        "также", "может", "который", "которая"
    }

    return {
        token for token in tokens
        if token not in stopwords
    }


def astra98_similarity(text_a, text_b):
    """Коэффициент сходства Жаккара."""
    a = astra98_tokenize(text_a)
    b = astra98_tokenize(text_b)

    if not a or not b:
        return 0.0

    union = a | b

    if not union:
        return 0.0

    return len(a & b) / len(union)


def astra98_analyze_source(result):
    """Полный профиль одного найденного материала."""
    metadata = astra98_extract_source_metadata(result)
    quality = astra98_source_quality_score(metadata)

    metadata.update({
        "quality_score": quality["quality"],
        "freshness_score": quality["freshness"]["score"],
        "freshness_known": quality["freshness"]["known"],
        "age_days": quality["freshness"]["age_days"]
    })

    return metadata


def astra98_group_sources_by_domain(results):
    """Группирует публикации по доменам."""
    groups = defaultdict(list)

    for result in results:
        metadata = astra98_analyze_source(result)

        domain = (
            metadata["domain"]
            or "unknown"
        )

        groups[domain].append(metadata)

    return dict(groups)


def astra98_find_independent_confirmations(results):
    """
    Определяет материалы с разных доменов,
    которые имеют похожие заголовки и описания.

    Сходство не доказывает независимость публикаций.
    """
    analyzed = [
        astra98_analyze_source(item)
        for item in results
    ]

    confirmations = []

    for index, first in enumerate(analyzed):
        first_text = (
            first.get("title", "") + " " +
            first.get("snippet", "")
        )

        matching = []

        for second in analyzed[index + 1:]:
            if (
                not first["domain"]
                or not second["domain"]
                or first["domain"] == second["domain"]
            ):
                continue

            second_text = (
                second.get("title", "") + " " +
                second.get("snippet", "")
            )

            similarity = astra98_similarity(
                first_text,
                second_text
            )

            if similarity >= 0.15:
                matching.append({
                    "domain": second["domain"],
                    "url": second["url"],
                    "similarity": round(similarity, 3)
                })

        if matching:
            confirmations.append({
                "source": first["domain"],
                "url": first["url"],
                "possible_confirmations": matching
            })

    return confirmations


def astra98_detect_possible_conflicts(results):
    """
    Ищет публикации с похожей тематикой,
    но различающимися числовыми утверждениями.
    Это сигнал для ручной/углублённой проверки,
    а не доказательство фактического противоречия.
    """
    analyzed = [
        astra98_analyze_source(item)
        for item in results
    ]

    conflicts = []

    for index, first in enumerate(analyzed):
        first_text = (
            first.get("title", "") + " " +
            first.get("snippet", "")
        )

        first_numbers = set(
            re.findall(
                r"\b\d+(?:[.,]\d+)?%?\b",
                first_text
            )
        )

        if not first_numbers:
            continue

        for second in analyzed[index + 1:]:
            if (
                first["domain"]
                and first["domain"] == second["domain"]
            ):
                continue

            second_text = (
                second.get("title", "") + " " +
                second.get("snippet", "")
            )

            similarity = astra98_similarity(
                first_text,
                second_text
            )

            if similarity < 0.20:
                continue

            second_numbers = set(
                re.findall(
                    r"\b\d+(?:[.,]\d+)?%?\b",
                    second_text
                )
            )

            if (
                second_numbers
                and first_numbers != second_numbers
            ):
                conflicts.append({
                    "source_a": first["domain"],
                    "source_b": second["domain"],
                    "url_a": first["url"],
                    "url_b": second["url"],
                    "numbers_a": sorted(first_numbers),
                    "numbers_b": sorted(second_numbers),
                    "similarity": round(similarity, 3),
                    "status": "requires_verification"
                })

    return conflicts


def astra98_rank_sources(results):
    """Сортирует источники по качеству и свежести."""
    ranked = []

    for result in results:
        metadata = astra98_analyze_source(result)

        quality = metadata["quality_score"]
        freshness = metadata["freshness_score"]

        # Качество важнее свежести.
        final_score = (
            quality * 0.70
            + freshness * 0.30
        )

        ranked.append({
            "original": result,
            "metadata": metadata,
            "score": round(final_score, 2)
        })

    ranked.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return ranked


def astra98_source_intelligence(results):
    """Запускает полный анализ массива источников."""
    results = list(results or [])

    ranked = astra98_rank_sources(results)

    groups = astra98_group_sources_by_domain(results)

    confirmations = (
        astra98_find_independent_confirmations(results)
    )

    conflicts = (
        astra98_detect_possible_conflicts(results)
    )

    unique_domains = {
        astra98_get_domain(
            astra98_result_value(
                item, "url", "link"
            )
        )
        for item in results
    }

    unique_domains.discard("")

    return {
        "engine": "ASTRA SOURCE INTELLIGENCE 9.8",
        "total_sources": len(results),
        "unique_domains": len(unique_domains),
        "ranked_sources": ranked,
        "domain_groups": groups,
        "possible_confirmations": confirmations,
        "possible_conflicts": conflicts,
        "warnings": [
            "Domain category is heuristic.",
            "Source score does not prove factual accuracy.",
            "Similar publications may share the same original source.",
            "Possible conflicts require claim-level verification."
        ]
    }


ASTRA98_SOURCE_LOG.info(
    "SOURCE INTELLIGENCE 9.8 loaded"
)

# ============================================================
# NEAI ASTRA 9.8 — PART 5/8
# ASTRA UNIFIED TRUTH ENGINE
# ============================================================

import re
import time
import logging
import hashlib
from collections import defaultdict

ASTRA98_TRUTH_LOG = logging.getLogger(
    "NEAI.ASTRA98.TRUTH_ENGINE"
)


def astra98_claim_id(text):
    """Создаёт стабильный идентификатор утверждения."""
    normalized = " ".join(
        str(text or "").lower().split()
    )

    return hashlib.sha256(
        normalized.encode("utf-8")
    ).hexdigest()[:20]


def astra98_extract_claim_candidates(result):
    """
    Извлекает предложения-кандидаты из заголовка
    и описания публикации.

    Это предварительное извлечение, а не полноценное
    семантическое понимание текста.
    """
    metadata = astra98_extract_source_metadata(result)

    combined = (
        metadata.get("title", "") + ". " +
        metadata.get("snippet", "")
    )

    sentences = re.split(
        r"(?<=[.!?])\s+",
        combined
    )

    output = []

    for sentence in sentences:
        sentence = " ".join(sentence.split()).strip()

        if len(sentence) < 25:
            continue

        if len(sentence) > 1200:
            sentence = sentence[:1200]

        output.append({
            "text": sentence,
            "source_url": metadata.get("url"),
            "source_domain": metadata.get("domain"),
            "source_category": metadata.get("category"),
            "published": metadata.get("published"),
            "claim_id": astra98_claim_id(sentence)
        })

    return output


def astra98_claim_similarity(claim_a, claim_b):
    """Оценивает сходство двух утверждений."""
    return astra98_similarity(
        claim_a.get("text", ""),
        claim_b.get("text", "")
    )


def astra98_normalize_claims(results):
    """Извлекает и удаляет точные дубликаты утверждений."""
    claims = []
    seen = set()

    for result in results:
        candidates = astra98_extract_claim_candidates(
            result
        )

        for claim in candidates:
            claim_id = claim["claim_id"]

            if claim_id in seen:
                continue

            seen.add(claim_id)
            claims.append(claim)

    return claims


def astra98_group_similar_claims(
    claims,
    similarity_threshold=0.25
):
    """
    Формирует группы похожих утверждений.

    Важно: сходство текста не означает, что утверждения
    логически эквивалентны.
    """
    groups = []
    assigned = set()

    for index, claim in enumerate(claims):
        if index in assigned:
            continue

        group = [claim]
        assigned.add(index)

        for other_index in range(
            index + 1,
            len(claims)
        ):
            if other_index in assigned:
                continue

            other = claims[other_index]

            similarity = astra98_claim_similarity(
                claim,
                other
            )

            if similarity >= similarity_threshold:
                group.append(other)
                assigned.add(other_index)

        groups.append(group)

    return groups


def astra98_claim_evidence(group):
    """Оценивает доказательную поддержку группы."""
    domains = set()
    quality_scores = []
    freshness_scores = []
    urls = []

    for claim in group:
        domain = claim.get("source_domain")

        if domain:
            domains.add(domain)

        metadata = {
            "url": claim.get("source_url", ""),
            "domain": domain or "",
            "title": claim.get("text", ""),
            "snippet": claim.get("text", ""),
            "published": claim.get("published"),
            "category": claim.get(
                "source_category",
                "general"
            )
        }

        quality = astra98_source_quality_score(
            metadata
        )

        quality_scores.append(
            quality["quality"]
        )

        freshness_scores.append(
            quality["freshness"]["score"]
        )

        if claim.get("source_url"):
            urls.append(claim["source_url"])

    independent_domains = len(domains)

    average_quality = (
        sum(quality_scores) / len(quality_scores)
        if quality_scores else 0
    )

    average_freshness = (
        sum(freshness_scores) / len(freshness_scores)
        if freshness_scores else 0
    )

    # Количество источников учитывается с ограничением.
    corroboration = min(
        independent_domains / 4,
        1.0
    ) * 100

    confidence = (
        average_quality * 0.45
        + average_freshness * 0.15
        + corroboration * 0.40
    )

    if independent_domains >= 3 and confidence >= 75:
        status = "strong_support"
    elif independent_domains >= 2 and confidence >= 60:
        status = "moderate_support"
    elif independent_domains >= 1:
        status = "limited_support"
    else:
        status = "unverified"

    return {
        "confidence": round(confidence, 2),
        "status": status,
        "independent_domains": independent_domains,
        "domains": sorted(domains),
        "average_source_quality": round(
            average_quality, 2
        ),
        "average_freshness": round(
            average_freshness, 2
        ),
        "evidence_urls": list(dict.fromkeys(urls))
    }


def astra98_detect_claim_contradictions(groups):
    """
    Ищет группы с общей тематикой и различающимися числами.

    Это только сигнал для проверки: числа могут относиться
    к разным датам, регионам, единицам измерения или выборкам.
    """
    conflicts = []

    prepared = []

    for group in groups:
        if not group:
            continue

        combined = " ".join(
            claim.get("text", "")
            for claim in group
        )

        numbers = set(
            re.findall(
                r"\b\d+(?:[.,]\d+)?%?\b",
                combined
            )
        )

        prepared.append({
            "group": group,
            "text": combined,
            "numbers": numbers
        })

    for index, first in enumerate(prepared):
        for second in prepared[index + 1:]:
            similarity = astra98_similarity(
                first["text"],
                second["text"]
            )

            if similarity < 0.20:
                continue

            if (
                first["numbers"]
                and second["numbers"]
                and first["numbers"] != second["numbers"]
            ):
                conflicts.append({
                    "claim_a": first["text"][:500],
                    "claim_b": second["text"][:500],
                    "numbers_a": sorted(first["numbers"]),
                    "numbers_b": sorted(second["numbers"]),
                    "similarity": round(similarity, 3),
                    "status": "needs_contextual_review"
                })

    return conflicts


def astra98_build_truth_report(results, query=""):
    """
    Основной конвейер Truth Engine:
    1. Извлечение утверждений.
    2. Нормализация.
    3. Группировка.
    4. Оценка доказательств.
    5. Выявление возможных конфликтов.
    """
    started = time.monotonic()

    results = list(results or [])

    claims = astra98_normalize_claims(results)

    groups = astra98_group_similar_claims(
        claims,
        similarity_threshold=0.25
    )

    evaluated_groups = []

    for group in groups:
        evidence = astra98_claim_evidence(group)

        evaluated_groups.append({
            "representative_claim": group[0]["text"],
            "claims": group,
            "evidence": evidence
        })

    evaluated_groups.sort(
        key=lambda item: item["evidence"]["confidence"],
        reverse=True
    )

    conflicts = astra98_detect_claim_contradictions(
        groups
    )

    strong = sum(
        1 for item in evaluated_groups
        if item["evidence"]["status"] == "strong_support"
    )

    moderate = sum(
        1 for item in evaluated_groups
        if item["evidence"]["status"] == "moderate_support"
    )

    limited = sum(
        1 for item in evaluated_groups
        if item["evidence"]["status"] == "limited_support"
    )

    if strong:
        overall_status = "well_supported"
    elif moderate:
        overall_status = "partially_supported"
    elif limited:
        overall_status = "limited_evidence"
    else:
        overall_status = "insufficient_evidence"

    elapsed = time.monotonic() - started

    report = {
        "engine": "ASTRA UNIFIED TRUTH ENGINE 9.8",
        "query": query,
        "status": overall_status,
        "created_at": time.time(),
        "processing_seconds": round(elapsed, 3),
        "statistics": {
            "input_sources": len(results),
            "extracted_claims": len(claims),
            "claim_groups": len(groups),
            "strong_groups": strong,
            "moderate_groups": moderate,
            "limited_groups": limited,
            "possible_conflicts": len(conflicts)
        },
        "claims": evaluated_groups,
        "possible_conflicts": conflicts,
        "limitations": [
            "Claims are extracted from available titles and snippets.",
            "Text similarity does not establish logical equivalence.",
            "Domain diversity does not guarantee source independence.",
            "Numerical differences are not necessarily contradictions.",
            "Confidence is heuristic and not a probability of truth.",
            "Primary documents must be checked before strong conclusions."
        ]
    }

    ASTRA98_TRUTH_LOG.info(
        "Truth analysis completed: claims=%s groups=%s conflicts=%s",
        len(claims),
        len(groups),
        len(conflicts)
    )

    return report


def astra98_truth_summary(report):
    """Формирует краткую текстовую сводку."""
    report = report or {}

    stats = report.get("statistics", {})

    lines = [
        "ASTRA UNIFIED TRUTH ENGINE 9.8",
        "",
        f"Статус: {report.get('status', 'unknown')}",
        f"Источников: {stats.get('input_sources', 0)}",
        f"Утверждений: {stats.get('extracted_claims', 0)}",
        f"Групп утверждений: {stats.get('claim_groups', 0)}",
        f"Сильная поддержка: {stats.get('strong_groups', 0)}",
        f"Средняя поддержка: {stats.get('moderate_groups', 0)}",
        f"Ограниченная поддержка: {stats.get('limited_groups', 0)}",
        f"Возможные конфликты: {stats.get('possible_conflicts', 0)}",
        "",
        "Наиболее поддержанные утверждения:"
    ]

    for item in report.get("claims", [])[:5]:
        evidence = item.get("evidence", {})

        lines.append(
            f"\n• {item.get('representative_claim', '')[:350]}"
        )

        lines.append(
            "  Уровень: "
            + str(evidence.get("status", "unknown"))
        )

        lines.append(
            "  Уверенность: "
            + str(evidence.get("confidence", 0))
            + "/100"
        )

        lines.append(
            "  Независимых доменов: "
            + str(evidence.get("independent_domains", 0))
        )

    if report.get("possible_conflicts"):
        lines.append("\nВозможные противоречия требуют проверки.")

    return "\n".join(lines)


ASTRA98_TRUTH_LOG.info(
    "UNIFIED TRUTH ENGINE 9.8 loaded"
)

# ============================================================
# NEAI ASTRA 9.8 — PART 6/8
# ASTRA GENESIS DATABASE
# ============================================================

import sqlite3
import json
import time
import hashlib
import logging
import re
from pathlib import Path
from contextlib import contextmanager

ASTRA98_DB_LOG = logging.getLogger(
    "NEAI.ASTRA98.GENESIS_DATABASE"
)

ASTRA98_GENESIS_DB_PATH = str(
    Path(
        globals().get(
            "ASTRA98_GENESIS_DB_PATH",
            "astra_genesis_database.sqlite3"
        )
    )
)


class Astra98GenesisDatabase:

    def __init__(self, database_path=None):
        self.database_path = (
            database_path or ASTRA98_GENESIS_DB_PATH
        )

        self.initialize()

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(
            self.database_path,
            timeout=30
        )

        conn.row_factory = sqlite3.Row

        try:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=30000")
            yield conn
            conn.commit()

        except Exception:
            conn.rollback()
            raise

        finally:
            conn.close()

    @staticmethod
    def normalize(text):
        return " ".join(
            str(text or "").lower().split()
        )

    @classmethod
    def fingerprint(cls, category, content):
        raw = (
            cls.normalize(category)
            + "|"
            + cls.normalize(content)
        )

        return hashlib.sha256(
            raw.encode("utf-8")
        ).hexdigest()

    def initialize(self):
        with self.connection() as conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS genesis_knowledge (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    knowledge_uid TEXT UNIQUE NOT NULL,
                    fingerprint TEXT UNIQUE NOT NULL,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_url TEXT,
                    source_domain TEXT,
                    source_type TEXT,
                    confidence REAL DEFAULT 0,
                    verification_status TEXT DEFAULT 'unverified',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    last_verified_at REAL,
                    expires_at REAL,
                    metadata_json TEXT DEFAULT '{}'
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS genesis_sources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    knowledge_id INTEGER NOT NULL,
                    source_url TEXT NOT NULL,
                    source_domain TEXT,
                    source_title TEXT,
                    source_date TEXT,
                    source_quality REAL DEFAULT 0,
                    collected_at REAL NOT NULL,
                    FOREIGN KEY(knowledge_id)
                    REFERENCES genesis_knowledge(id)
                    ON DELETE CASCADE
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS genesis_relations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id INTEGER NOT NULL,
                    target_id INTEGER NOT NULL,
                    relation_type TEXT NOT NULL,
                    strength REAL DEFAULT 0,
                    created_at REAL NOT NULL,
                    UNIQUE(source_id, target_id, relation_type),
                    FOREIGN KEY(source_id)
                    REFERENCES genesis_knowledge(id)
                    ON DELETE CASCADE,
                    FOREIGN KEY(target_id)
                    REFERENCES genesis_knowledge(id)
                    ON DELETE CASCADE
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS genesis_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    knowledge_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    old_content TEXT,
                    new_content TEXT,
                    timestamp REAL NOT NULL,
                    FOREIGN KEY(knowledge_id)
                    REFERENCES genesis_knowledge(id)
                    ON DELETE CASCADE
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS genesis_fts (
                    knowledge_id INTEGER PRIMARY KEY,
                    title TEXT,
                    content TEXT,
                    category TEXT,
                    FOREIGN KEY(knowledge_id)
                    REFERENCES genesis_knowledge(id)
                    ON DELETE CASCADE
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_genesis_category
                ON genesis_knowledge(category)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_genesis_created
                ON genesis_knowledge(created_at)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_genesis_status
                ON genesis_knowledge(verification_status)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_genesis_domain
                ON genesis_knowledge(source_domain)
            """)

        ASTRA98_DB_LOG.info(
            "GENESIS DATABASE initialized: %s",
            self.database_path
        )

    def add_knowledge(
        self,
        category,
        title,
        content,
        source_url=None,
        source_domain=None,
        source_type="web",
        confidence=0,
        verification_status="unverified",
        metadata=None,
        expires_at=None
    ):
        """Добавляет новое знание с проверкой дубликатов."""

        category = str(category or "general").strip()
        title = str(title or "").strip()
        content = str(content or "").strip()

        if not title or not content:
            raise ValueError(
                "Knowledge title and content are required"
            )

        confidence = max(
            0.0,
            min(float(confidence), 100.0)
        )

        allowed_statuses = {
            "unverified",
            "partially_verified",
            "verified",
            "disputed",
            "outdated"
        }

        if verification_status not in allowed_statuses:
            verification_status = "unverified"

        fingerprint = self.fingerprint(
            category,
            content
        )

        knowledge_uid = (
            "GENESIS-"
            + hashlib.sha256(
                (
                    fingerprint + str(time.time_ns())
                ).encode()
            ).hexdigest()[:20].upper()
        )

        now = time.time()

        metadata_json = json.dumps(
            metadata or {},
            ensure_ascii=False,
            default=str
        )

        with self.connection() as conn:

            existing = conn.execute(
                """
                SELECT id, knowledge_uid
                FROM genesis_knowledge
                WHERE fingerprint=?
                """,
                (fingerprint,)
            ).fetchone()

            if existing:
                knowledge_id = existing["id"]

                if source_url:
                    conn.execute(
                        """
                        INSERT INTO genesis_sources (
                            knowledge_id,
                            source_url,
                            source_domain,
                            source_quality,
                            collected_at
                        )
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            knowledge_id,
                            source_url,
                            source_domain,
                            confidence,
                            now
                        )
                    )

                return {
                    "status": "duplicate",
                    "id": knowledge_id,
                    "uid": existing["knowledge_uid"]
                }

            cursor = conn.execute(
                """
                INSERT INTO genesis_knowledge (
                    knowledge_uid,
                    fingerprint,
                    category,
                    title,
                    content,
                    source_url,
                    source_domain,
                    source_type,
                    confidence,
                    verification_status,
                    created_at,
                    updated_at,
                    expires_at,
                    metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    knowledge_uid,
                    fingerprint,
                    category,
                    title,
                    content,
                    source_url,
                    source_domain,
                    source_type,
                    confidence,
                    verification_status,
                    now,
                    now,
                    expires_at,
                    metadata_json
                )
            )

            knowledge_id = cursor.lastrowid

            if source_url:
                conn.execute(
                    """
                    INSERT INTO genesis_sources (
                        knowledge_id,
                        source_url,
                        source_domain,
                        source_quality,
                        collected_at
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        knowledge_id,
                        source_url,
                        source_domain,
                        confidence,
                        now
                    )
                )

            conn.execute(
                """
                INSERT INTO genesis_fts (
                    knowledge_id,
                    title,
                    content,
                    category
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    knowledge_id,
                    title,
                    content,
                    category
                )
            )

            conn.execute(
                """
                INSERT INTO genesis_history (
                    knowledge_id,
                    action,
                    new_content,
                    timestamp
                )
                VALUES (?, 'created', ?, ?)
                """,
                (
                    knowledge_id,
                    content,
                    now
                )
            )

        return {
            "status": "created",
            "id": knowledge_id,
            "uid": knowledge_uid
        }

    def get_knowledge(self, knowledge_id):
        with self.connection() as conn:

            row = conn.execute(
                """
                SELECT *
                FROM genesis_knowledge
                WHERE id=?
                """,
                (knowledge_id,)
            ).fetchone()

            if not row:
                return None

            result = dict(row)

            result["metadata"] = json.loads(
                result.pop("metadata_json") or "{}"
            )

            return result

    def search(self, query, limit=20):
        """Полнотекстовый поиск с резервным LIKE."""
        query = str(query or "").strip()

        if not query:
            return []

        limit = max(1, min(int(limit), 100))

        tokens = re.findall(
            r"[\w-]+",
            query,
            flags=re.UNICODE
        )

        with self.connection() as conn:

            results = []

            # Сначала пробуем FTS5, если он доступен.
            if tokens:
                try:
                    expression = " OR ".join(
                        '"' + token.replace('"', '""') + '"'
                        for token in tokens
                    )

                    rows = conn.execute(
                        """
                        SELECT k.*
                        FROM genesis_fts f
                        JOIN genesis_knowledge k
                          ON k.id=f.knowledge_id
                        WHERE genesis_fts MATCH ?
                        LIMIT ?
                        """,
                        (expression, limit)
                    ).fetchall()

                    results = [
                        dict(row) for row in rows
                    ]

                except sqlite3.OperationalError:
                    results = []

            # Резервный поиск работает без FTS5.
            if not results:
                pattern = "%" + query[:200] + "%"

                rows = conn.execute(
                    """
                    SELECT *
                    FROM genesis_knowledge
                    WHERE title LIKE ?
                       OR content LIKE ?
                       OR category LIKE ?
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (
                        pattern,
                        pattern,
                        pattern,
                        limit
                    )
                ).fetchall()

                results = [
                    dict(row) for row in rows
                ]

            return results

    def add_relation(
        self,
        source_id,
        target_id,
        relation_type,
        strength=0.5
    ):
        """Создаёт связь между двумя знаниями."""

        if source_id == target_id:
            return False

        strength = max(
            0.0,
            min(float(strength), 1.0)
        )

        with self.connection() as conn:

            conn.execute(
                """
                INSERT OR IGNORE INTO genesis_relations (
                    source_id,
                    target_id,
                    relation_type,
                    strength,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    target_id,
                    str(relation_type),
                    strength,
                    time.time()
                )
            )

        return True

    def get_relations(self, knowledge_id):
        with self.connection() as conn:

            rows = conn.execute(
                """
                SELECT
                    r.relation_type,
                    r.strength,
                    k.id,
                    k.knowledge_uid,
                    k.title,
                    k.category
                FROM genesis_relations r
                JOIN genesis_knowledge k
                  ON k.id=r.target_id
                WHERE r.source_id=?

                UNION ALL

                SELECT
                    r.relation_type,
                    r.strength,
                    k.id,
                    k.knowledge_uid,
                    k.title,
                    k.category
                FROM genesis_relations r
                JOIN genesis_knowledge k
                  ON k.id=r.source_id
                WHERE r.target_id=?
                """,
                (knowledge_id, knowledge_id)
            ).fetchall()

            return [
                dict(row) for row in rows
            ]

    def update_knowledge(
        self,
        knowledge_id,
        new_content,
        verification_status=None,
        confidence=None
    ):
        """Обновляет знание с записью истории."""

        new_content = str(new_content or "").strip()

        if not new_content:
            raise ValueError("Content cannot be empty")

        now = time.time()

        with self.connection() as conn:

            old = conn.execute(
                """
                SELECT *
                FROM genesis_knowledge
                WHERE id=?
                """,
                (knowledge_id,)
            ).fetchone()

            if not old:
                return False

            old_content = old["content"]

            new_fingerprint = self.fingerprint(
                old["category"],
                new_content
            )

            duplicate = conn.execute(
                """
                SELECT id
                FROM genesis_knowledge
                WHERE fingerprint=?
                  AND id != ?
                """,
                (new_fingerprint, knowledge_id)
            ).fetchone()

            if duplicate:
                return False

            status = (
                verification_status
                if verification_status in {
                    "unverified",
                    "partially_verified",
                    "verified",
                    "disputed",
                    "outdated"
                }
                else old["verification_status"]
            )

            score = (
                max(0.0, min(float(confidence), 100.0))
                if confidence is not None
                else old["confidence"]
            )

            conn.execute(
                """
                UPDATE genesis_knowledge
                SET content=?,
                    fingerprint=?,
                    verification_status=?,
                    confidence=?,
                    updated_at=?
                WHERE id=?
                """,
                (
                    new_content,
                    new_fingerprint,
                    status,
                    score,
                    now,
                    knowledge_id
                )
            )

            conn.execute(
                """
                UPDATE genesis_fts
                SET content=?
                WHERE knowledge_id=?
                """,
                (new_content, knowledge_id)
            )

            conn.execute(
                """
                INSERT INTO genesis_history (
                    knowledge_id,
                    action,
                    old_content,
                    new_content,
                    timestamp
                )
                VALUES (?, 'updated', ?, ?, ?)
                """,
                (
                    knowledge_id,
                    old_content,
                    new_content,
                    now
                )
            )

        return True

    def get_history(self, knowledge_id, limit=50):
        limit = max(1, min(int(limit), 200))

        with self.connection() as conn:

            rows = conn.execute(
                """
                SELECT *
                FROM genesis_history
                WHERE knowledge_id=?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (knowledge_id, limit)
            ).fetchall()

            return [
                dict(row) for row in rows
            ]

    def mark_outdated(self):
        """Помечает знания с истёкшим сроком актуальности."""
        now = time.time()

        with self.connection() as conn:

            cursor = conn.execute(
                """
                UPDATE genesis_knowledge
                SET verification_status='outdated',
                    updated_at=?
                WHERE expires_at IS NOT NULL
                  AND expires_at <= ?
                  AND verification_status != 'outdated'
                """,
                (now, now)
            )

            return cursor.rowcount

    def statistics(self):
        with self.connection() as conn:

            total = conn.execute(
                """
                SELECT COUNT(*) AS count
                FROM genesis_knowledge
                """
            ).fetchone()["count"]

            categories = conn.execute(
                """
                SELECT category, COUNT(*) AS count
                FROM genesis_knowledge
                GROUP BY category
                ORDER BY count DESC
                """
            ).fetchall()

            statuses = conn.execute(
                """
                SELECT verification_status,
                       COUNT(*) AS count
                FROM genesis_knowledge
                GROUP BY verification_status
                """
            ).fetchall()

            sources = conn.execute(
                """
                SELECT COUNT(*) AS count
                FROM genesis_sources
                """
            ).fetchone()["count"]

            relations = conn.execute(
                """
                SELECT COUNT(*) AS count
                FROM genesis_relations
                """
            ).fetchone()["count"]

            return {
                "database": "ASTRA GENESIS DATABASE",
                "total_knowledge": total,
                "total_sources": sources,
                "total_relations": relations,
                "categories": [
                    dict(row) for row in categories
                ],
                "verification_statuses": [
                    dict(row) for row in statuses
                ]
            }


# ============================================================
# GLOBAL DATABASE INSTANCE
# ============================================================

try:
    ASTRA98_GENESIS = Astra98GenesisDatabase()

    ASTRA98_DB_LOG.info(
        "ASTRA GENESIS DATABASE 9.8 ONLINE"
    )

except Exception:
    ASTRA98_GENESIS = None

    ASTRA98_DB_LOG.exception(
        "ASTRA GENESIS DATABASE initialization failed"
    )

# ============================================================
# NEAI ASTRA 9.8 — PART 7/8
# DIAGNOSTICS & SELF-REPAIR ENGINE
# ============================================================

import os
import time
import json
import sqlite3
import asyncio
import logging
import traceback
import importlib
from pathlib import Path
from collections import defaultdict, deque

ASTRA98_DIAG_LOG = logging.getLogger(
    "NEAI.ASTRA98.DIAGNOSTICS"
)

ASTRA98_DIAGNOSTIC_HISTORY = deque(maxlen=500)

ASTRA98_COMPONENT_STATUS = {}
ASTRA98_ERROR_COUNTERS = defaultdict(int)


def astra98_record_diagnostic(
    component,
    status,
    message=None,
    details=None
):
    """Сохраняет диагностическое событие."""
    event = {
        "component": str(component),
        "status": str(status),
        "message": str(message or ""),
        "details": details or {},
        "timestamp": time.time()
    }

    ASTRA98_DIAGNOSTIC_HISTORY.append(event)

    ASTRA98_COMPONENT_STATUS[
        str(component)
    ] = event

    if status in ("error", "critical"):
        ASTRA98_ERROR_COUNTERS[
            str(component)
        ] += 1

    return event


def astra98_check_python_runtime():
    """Проверяет среду выполнения."""
    import sys

    checks = {
        "python_version": sys.version,
        "platform": sys.platform,
        "working_directory": os.getcwd(),
        "asyncio_available": True,
        "sqlite_available": True
    }

    status = "healthy"

    if sys.version_info < (3, 10):
        status = "warning"

    astra98_record_diagnostic(
        "python_runtime",
        status,
        "Runtime inspection completed",
        checks
    )

    return {
        "status": status,
        "details": checks
    }


def astra98_check_database():
    """Проверяет целостность GENESIS DATABASE."""
    database = globals().get("ASTRA98_GENESIS")

    if database is None:
        return {
            "status": "unavailable",
            "error": "GENESIS DATABASE not initialized"
        }

    try:
        with database.connection() as conn:

            integrity = conn.execute(
                "PRAGMA quick_check"
            ).fetchone()[0]

            foreign_keys = conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            tables = conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type='table'
                """
            ).fetchall()

        status = (
            "healthy"
            if integrity == "ok" and not foreign_keys
            else "warning"
        )

        details = {
            "integrity": integrity,
            "foreign_key_errors": len(foreign_keys),
            "tables": [
                row[0] for row in tables
            ],
            "database_path": database.database_path
        }

        astra98_record_diagnostic(
            "genesis_database",
            status,
            "Database integrity check completed",
            details
        )

        return {
            "status": status,
            "details": details
        }

    except Exception as exc:
        astra98_record_diagnostic(
            "genesis_database",
            "critical",
            str(exc)
        )

        return {
            "status": "critical",
            "error": str(exc)
        }


def astra98_check_search_engine():
    """Проверяет наличие поискового ядра и провайдеров."""
    providers = astra98_get_providers()

    provider_report = []

    for provider in providers:
        name = getattr(
            provider,
            "name",
            provider.__class__.__name__
        )

        provider_report.append({
            "name": name,
            "enabled": getattr(
                provider,
                "enabled",
                True
            ),
            "health": astra98_provider_health(name)
        })

    search_engine = globals().get("ASTRA_SEARCH")

    status = (
        "healthy"
        if search_engine is not None and providers
        else "warning"
    )

    details = {
        "search_engine_available": (
            search_engine is not None
        ),
        "provider_count": len(providers),
        "providers": provider_report
    }

    astra98_record_diagnostic(
        "search_engine",
        status,
        "Search engine inspection completed",
        details
    )

    return {
        "status": status,
        "details": details
    }


def astra98_check_truth_engine():
    """Проверяет функции Truth Engine."""
    required = (
        "astra98_build_truth_report",
        "astra98_truth_summary",
        "astra98_source_intelligence"
    )

    missing = [
        name for name in required
        if not callable(globals().get(name))
    ]

    status = "healthy" if not missing else "warning"

    details = {
        "required_functions": list(required),
        "missing_functions": missing
    }

    astra98_record_diagnostic(
        "truth_engine",
        status,
        "Truth Engine inspection completed",
        details
    )

    return {
        "status": status,
        "details": details
    }


def astra98_check_genesis_api():
    """Проверяет доступность основных методов базы."""
    database = globals().get("ASTRA98_GENESIS")

    required = (
        "add_knowledge",
        "search",
        "update_knowledge",
        "add_relation",
        "statistics",
        "mark_outdated"
    )

    missing = []

    if database is None:
        missing = list(required)
    else:
        missing = [
            name for name in required
            if not callable(
                getattr(database, name, None)
            )
        ]

    status = "healthy" if not missing else "warning"

    details = {
        "database_initialized": database is not None,
        "missing_methods": missing
    }

    astra98_record_diagnostic(
        "genesis_api",
        status,
        "GENESIS API inspection completed",
        details
    )

    return {
        "status": status,
        "details": details
    }


def astra98_check_response_core():
    """Проверяет наличие функций отправки ответа."""
    required = (
        "astra98_safe_reply",
        "astra98_safe_edit",
        "astra98_normalize_report",
        "astra98_deliver_result"
    )

    missing = [
        name for name in required
        if not callable(globals().get(name))
    ]

    status = "healthy" if not missing else "warning"

    details = {
        "required_functions": list(required),
        "missing_functions": missing
    }

    astra98_record_diagnostic(
        "response_core",
        status,
        "Response Core inspection completed",
        details
    )

    return {
        "status": status,
        "details": details
    }


def astra98_run_diagnostics():
    """Полная проверка компонентов ASTRA 9.8."""
    started = time.monotonic()

    checks = {
        "runtime": astra98_check_python_runtime(),
        "database": astra98_check_database(),
        "search": astra98_check_search_engine(),
        "truth": astra98_check_truth_engine(),
        "genesis_api": astra98_check_genesis_api(),
        "response": astra98_check_response_core()
    }

    statuses = [
        item.get("status", "unknown")
        for item in checks.values()
    ]

    if "critical" in statuses:
        overall = "critical"
    elif "warning" in statuses or "unavailable" in statuses:
        overall = "degraded"
    else:
        overall = "healthy"

    report = {
        "engine": "NEAI ASTRA 9.8",
        "module": "DIAGNOSTICS",
        "status": overall,
        "timestamp": time.time(),
        "processing_seconds": round(
            time.monotonic() - started,
            3
        ),
        "checks": checks,
        "error_counters": dict(
            ASTRA98_ERROR_COUNTERS
        ),
        "recent_events": list(
            ASTRA98_DIAGNOSTIC_HISTORY
        )[-30:]
    }

    ASTRA98_DIAG_LOG.info(
        "Diagnostics completed: %s",
        overall
    )

    return report


def astra98_format_diagnostics(report=None):
    """Преобразует диагностику в Telegram-текст."""
    report = report or astra98_run_diagnostics()

    lines = [
        "NEAI ASTRA 9.8 — SYSTEM DIAGNOSTICS",
        "",
        f"Общий статус: {report.get('status')}",
        f"Время проверки: {report.get('processing_seconds')} сек.",
        ""
    ]

    for name, result in report.get(
        "checks", {}
    ).items():

        lines.append(
            f"{name}: {result.get('status')}"
        )

        error = result.get("error")

        if error:
            lines.append(
                f"  Ошибка: {error[:300]}"
            )

    lines.append("")
    lines.append(
        "Ошибок по компонентам:"
    )

    counters = report.get(
        "error_counters", {}
    )

    if counters:
        for component, count in counters.items():
            lines.append(
                f"• {component}: {count}"
            )
    else:
        lines.append("• Зарегистрированных ошибок нет")

    return "\n".join(lines)


async def astra98_async_component_check(
    component_name,
    check_function,
    timeout=15
):
    """Запускает проверку с ограничением времени."""
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(check_function),
            timeout=timeout
        )

        return {
            "component": component_name,
            "status": "completed",
            "result": result
        }

    except asyncio.TimeoutError:
        astra98_record_diagnostic(
            component_name,
            "warning",
            "Diagnostic timeout"
        )

        return {
            "component": component_name,
            "status": "timeout"
        }

    except Exception as exc:
        astra98_record_diagnostic(
            component_name,
            "error",
            str(exc)
        )

        return {
            "component": component_name,
            "status": "error",
            "error": str(exc)
        }


def astra98_safe_database_reinitialize():
    """
    Повторная инициализация БД.
    Не удаляет и не пересоздаёт существующую базу.
    """
    try:
        database = globals().get("ASTRA98_GENESIS")

        if database is None:
            database = Astra98GenesisDatabase()

            globals()["ASTRA98_GENESIS"] = database
        else:
            database.initialize()

        astra98_record_diagnostic(
            "genesis_database_recovery",
            "healthy",
            "Database initialization completed"
        )

        return {
            "status": "recovered",
            "database": database.database_path
        }

    except Exception as exc:
        astra98_record_diagnostic(
            "genesis_database_recovery",
            "critical",
            str(exc)
        )

        return {
            "status": "failed",
            "error": str(exc)
        }


def astra98_self_repair():
    """
    Безопасное восстановление доступных компонентов.
    Не удаляет данные и не перезапускает весь процесс.
    """
    actions = {}

    actions["database"] = (
        astra98_safe_database_reinitialize()
    )

    actions["diagnostics"] = (
        astra98_run_diagnostics()
    )

    recovered = (
        actions["database"].get("status")
        == "recovered"
    )

    return {
        "engine": "ASTRA SELF-REPAIR 9.8",
        "status": (
            "completed"
            if recovered
            else "partial"
        ),
        "actions": actions,
        "timestamp": time.time()
    }


def astra98_get_system_health():
    """Компактная сводка состояния системы."""
    report = astra98_run_diagnostics()

    checks = report.get("checks", {})

    return {
        "status": report.get("status"),
        "components": {
            name: item.get("status")
            for name, item in checks.items()
        },
        "registered_errors": sum(
            ASTRA98_ERROR_COUNTERS.values()
        ),
        "timestamp": report.get("timestamp")
    }


ASTRA98_DIAG_LOG.info(
    "DIAGNOSTICS & SELF-REPAIR 9.8 loaded"
)

# ============================================================
# NEAI ASTRA 9.8 — PART 8/8
# FINAL INTEGRATION
# SEARCH + RECOVERY + SOURCE INTELLIGENCE
# + TRUTH ENGINE + GENESIS DATABASE
# + GUARANTEED TELEGRAM RESPONSE
# ============================================================

import asyncio
import logging
import time
import traceback

ASTRA98_FINAL_LOG = logging.getLogger(
    "NEAI.ASTRA98.FINAL"
)


# ------------------------------------------------------------
# 1. NORMALIZE SOURCE RECORDS
# ------------------------------------------------------------

def astra98_normalize_source(source):
    """Приводит найденный материал к единому формату."""

    if isinstance(source, dict):
        item = dict(source)
    else:
        item = {
            "title": astra98_result_value(
                source, "title", "name"
            ),
            "url": astra98_result_value(
                source, "url", "link"
            ),
            "snippet": astra98_result_value(
                source, "snippet", "description", "content"
            )
        }

    if not item.get("url"):
        item["url"] = item.get("link", "")

    if not item.get("snippet"):
        item["snippet"] = (
            item.get("description")
            or item.get("content")
            or ""
        )

    if not item.get("title"):
        item["title"] = (
            item.get("name")
            or item.get("url")
            or "Untitled source"
        )

    return item


def astra98_merge_sources(*collections):
    """Объединяет материалы без повторов."""

    output = []
    seen = set()

    for collection in collections:
        for source in collection or []:
            item = astra98_normalize_source(source)

            fingerprint = astra98_result_fingerprint(item)

            if fingerprint and fingerprint in seen:
                continue

            if fingerprint:
                seen.add(fingerprint)

            output.append(item)

    return output


# ------------------------------------------------------------
# 2. SAVE NEW KNOWLEDGE
# ------------------------------------------------------------

def astra98_ingest_sources(query, sources):
    """Сохраняет новые материалы в GENESIS DATABASE."""

    database = globals().get("ASTRA98_GENESIS")

    if database is None:
        return {
            "status": "unavailable",
            "saved": 0,
            "duplicates": 0,
            "errors": []
        }

    saved = 0
    duplicates = 0
    errors = []

    for source in sources:
        try:
            item = astra98_normalize_source(source)

            title = str(
                item.get("title", "")
            ).strip()

            snippet = str(
                item.get("snippet", "")
            ).strip()

            url = str(
                item.get("url", "")
            ).strip()

            # Не сохраняем пустые записи.
            if not title or len(snippet) < 30:
                continue

            domain = astra98_get_domain(url)

            result = database.add_knowledge(
                category="research",
                title=title[:500],
                content=snippet[:12000],
                source_url=url or None,
                source_domain=domain or None,
                source_type="web",
                confidence=0,
                verification_status="unverified",
                metadata={
                    "query": query,
                    "collected_by": "NEAI ASTRA 9.8",
                    "source_metadata": {
                        "published": item.get("published"),
                        "provider": item.get("provider")
                    }
                }
            )

            if result.get("status") == "created":
                saved += 1
            elif result.get("status") == "duplicate":
                duplicates += 1

        except Exception as exc:
            errors.append(str(exc)[:300])

            ASTRA98_FINAL_LOG.exception(
                "GENESIS ingestion failed"
            )

    return {
        "status": "completed",
        "saved": saved,
        "duplicates": duplicates,
        "errors": errors[:20]
    }


# ------------------------------------------------------------
# 3. OPTIONAL RECOVERY SEARCH
# ------------------------------------------------------------

async def astra98_supplemental_search(
    query,
    current_sources,
    timeout=45
):
    """
    Запускает резервный поиск, если основной движок
    вернул слишком мало материалов.
    """

    if len(current_sources) >= 3:
        return {
            "status": "not_needed",
            "results": []
        }

    recovery = globals().get(
        "astra98_recover_search"
    )

    if not callable(recovery):
        return {
            "status": "unavailable",
            "results": []
        }

    try:
        result = await asyncio.wait_for(
            recovery(query),
            timeout=timeout
        )

        return {
            "status": result.get("status", "unknown"),
            "results": result.get("results", []),
            "errors": result.get("errors", [])
        }

    except asyncio.TimeoutError:
        ASTRA98_FINAL_LOG.warning(
            "Supplemental search timeout"
        )

        return {
            "status": "timeout",
            "results": []
        }

    except asyncio.CancelledError:
        raise

    except Exception as exc:
        ASTRA98_FINAL_LOG.exception(
            "Supplemental search failed"
        )

        return {
            "status": "error",
            "results": [],
            "errors": [str(exc)[:300]]
        }


# ------------------------------------------------------------
# 4. ENRICH RESEARCH REPORT
# ------------------------------------------------------------

async def astra98_enrich_report(query, report):
    """Подключает новые аналитические подсистемы."""

    report = astra98_normalize_report(report)

    existing_sources = report.get("sources", [])

    if not isinstance(existing_sources, list):
        existing_sources = []

    sources = astra98_merge_sources(
        existing_sources
    )

    # Резервный поиск при недостатке материалов.
    recovery = await astra98_supplemental_search(
        query,
        sources
    )

    sources = astra98_merge_sources(
        sources,
        recovery.get("results", [])
    )

    report["sources"] = sources

    # Анализ качества источников.
    try:
        report["source_intelligence"] = (
            astra98_source_intelligence(sources)
        )

    except Exception:
        ASTRA98_FINAL_LOG.exception(
            "Source intelligence failed"
        )

        report["source_intelligence"] = {
            "status": "error"
        }

    # Проверка утверждений.
    try:
        truth_report = astra98_build_truth_report(
            sources,
            query=query
        )

        report["astra98_truth_report"] = truth_report

    except Exception:
        ASTRA98_FINAL_LOG.exception(
            "Truth Engine failed"
        )

        report["astra98_truth_report"] = {
            "status": "analysis_error"
        }

    # Сохранение знаний.
    try:
        report["genesis_ingestion"] = (
            astra98_ingest_sources(
                query,
                sources
            )
        )

    except Exception:
        ASTRA98_FINAL_LOG.exception(
            "GENESIS ingestion failed"
        )

        report["genesis_ingestion"] = {
            "status": "error"
        }

    # Информация о резервном поиске.
    report["astra98_recovery"] = {
        "status": recovery.get("status"),
        "additional_results": len(
            recovery.get("results", [])
        ),
        "errors": recovery.get("errors", [])
    }

    report["astra98_version"] = "9.8 FIXED INTELLIGENCE"

    report["astra98_statistics"] = {
        "total_sources": len(sources),
        "unique_domains": len({
            astra98_get_domain(
                item.get("url", "")
            )
            for item in sources
            if item.get("url")
        }),
        "recovery_status": recovery.get("status")
    }

    # Не объявляем пустой результат успешным исследованием.
    if sources and report.get("status") == "no_sources":
        report["status"] = "partial"

    return report


# ------------------------------------------------------------
# 5. SAFE TELEGRAM DELIVERY
# ------------------------------------------------------------

async def astra98_send_text(message, text_value):
    """Отправляет длинный текст отдельными сообщениями."""

    text_value = str(text_value or "").strip()

    if not text_value:
        return False

    chunk_size = 3800

    try:
        for start in range(0, len(text_value), chunk_size):
            await message.reply_text(
                text_value[start:start + chunk_size],
                disable_web_page_preview=True
            )

        return True

    except Exception:
        ASTRA98_FINAL_LOG.exception(
            "Telegram reply delivery failed"
        )
        return False


async def astra98_deliver_final_report(
    message,
    status_message,
    report
):
    """
    Главный принцип 9.8:
    отправка результата не зависит от успешного edit_text.
    """

    report = astra98_normalize_report(report)

    status = report.get("status", "unknown")

    try:
        summary = ASTRA_REPORTER.final_report(report)

    except Exception:
        ASTRA98_FINAL_LOG.exception(
            "Legacy reporter failed"
        )

        summary = (
            "NEAI ASTRA 9.8\n\n"
            f"Статус исследования: {status}\n"
            f"Найдено материалов: "
            f"{len(report.get('sources', []))}\n"
            f"Запрос: {report.get('query', 'не указан')}"
        )

    # Сначала отдельное сообщение с результатом.
    delivered = await astra98_send_text(
        message,
        "✦ NEAI ASTRA 9.8 | РЕЗУЛЬТАТ\n\n"
        + summary[:12000]
    )

    # Затем дополнительная аналитика.
    truth = report.get("astra98_truth_report", {})

    if truth and truth.get("status") != "analysis_error":
        try:
            truth_text = astra98_truth_summary(truth)

            await astra98_send_text(
                message,
                "✦ ASTRA UNIFIED TRUTH ENGINE\n\n"
                + truth_text
            )

        except Exception:
            ASTRA98_FINAL_LOG.exception(
                "Truth report delivery failed"
            )

    # Отдельная сводка источников.
    sources = report.get("sources", [])

    if sources:
        source_lines = [
            "📚 ИСТОЧНИКИ NEAI ASTRA 9.8",
            f"Всего материалов: {len(sources)}",
            ""
        ]

        for index, source in enumerate(
            sources[:20],
            start=1
        ):
            item = astra98_normalize_source(source)

            source_lines.append(
                f"{index}. {item.get('title', 'Без названия')}"
            )

            if item.get("url"):
                source_lines.append(item["url"])

            if item.get("snippet"):
                source_lines.append(
                    item["snippet"][:350]
                )

            source_lines.append("")

        await astra98_send_text(
            message,
            "\n".join(source_lines)
        )

        if len(sources) > 20:
            await astra98_send_text(
                message,
                f"В полном отчёте ещё {len(sources) - 20} материалов. "
                "Используй команды /sources или /export."
            )

    # Статусное сообщение редактируется только после отправки.
    try:
        final_status = (
            "✦ NEAI ASTRA 9.8\n"
            "Исследование завершено.\n"
            f"Статус: {status}\n"
            f"Материалов: {len(sources)}"
        )

        await astra98_safe_edit(
            status_message,
            final_status
        )

    except Exception:
        ASTRA98_FINAL_LOG.exception(
            "Status message update failed"
        )

    return delivered


# ------------------------------------------------------------
# 6. NEW RESEARCH HANDLER
# ------------------------------------------------------------

async def astra98_telegram_run_research(
    self,
    update,
    query,
    deep=True,
    autonomous=True
):
    """Новый основной обработчик исследования."""

    user_id = update.effective_user.id
    message = update.effective_message

    if not query or not str(query).strip():
        await astra98_safe_reply(
            message,
            "Укажи исследовательский запрос."
        )
        return

    lock = self.get_user_lock(user_id)

    if lock.locked():
        await astra98_safe_reply(
            message,
            "У тебя уже выполняется исследование. "
            "Дождись результата или используй /cancel."
        )
        return

    async with lock:

        mode = (
            "ГЛУБОКОЕ ИССЛЕДОВАНИЕ"
            if deep
            else "БЫСТРЫЙ ПОИСК"
        )

        status_message = await message.reply_text(
            "✦ NEAI ASTRA 9.8\n"
            f"{mode}\n\n"
            "Запускаю поисковое ядро, "
            "проверку источников и анализ..."
        )

        try:
            timeout = (
                getattr(
                    AstraConfig,
                    "RESEARCH_DEEP_TIMEOUT",
                    900
                )
                if deep
                else getattr(
                    AstraConfig,
                    "RESEARCH_QUICK_TIMEOUT",
                    180
                )
            )

            task = asyncio.create_task(
                astra_autonomous_research(
                    query=query,
                    deep=deep,
                    autonomous=autonomous
                )
            )

            started = time.monotonic()

            try:
                while not task.done():

                    remaining = (
                        timeout
                        - (time.monotonic() - started)
                    )

                    if remaining <= 0:
                        task.cancel()

                        try:
                            await task
                        except (
                            asyncio.CancelledError,
                            Exception
                        ):
                            pass

                        raise asyncio.TimeoutError(
                            "Research timeout"
                        )

                    try:
                        await asyncio.wait_for(
                            asyncio.shield(task),
                            timeout=min(
                                getattr(
                                    AstraConfig,
                                    "RESEARCH_HEARTBEAT_SECONDS",
                                    15
                                ),
                                remaining
                            )
                        )

                    except asyncio.TimeoutError:
                        elapsed = int(
                            time.monotonic() - started
                        )

                        await astra98_safe_edit(
                            status_message,
                            "✦ NEAI ASTRA 9.8\n"
                            "Исследование продолжается...\n"
                            f"Прошло: {elapsed} сек.\n"
                            "Собираю материалы и проверяю источники."
                        )

                report = await task

            finally:
                if not task.done():
                    task.cancel()

            report = astra98_normalize_report(report)

            report["query"] = query

            # Подключение дополнительных модулей.
            report = await astra98_enrich_report(
                query,
                report
            )

            # Сохраняем отчёт пользователя.
            self.user_researches[user_id] = report

            try:
                self.stats["research_requests"] += 1
            except Exception:
                ASTRA98_FINAL_LOG.warning(
                    "Research statistics unavailable"
                )

            # Отправляем результат независимо от edit_text.
            await astra98_deliver_final_report(
                message,
                status_message,
                report
            )

            ASTRA98_FINAL_LOG.info(
                "Research completed: user=%s status=%s sources=%s",
                user_id,
                report.get("status"),
                len(report.get("sources", []))
            )

        except asyncio.TimeoutError:

            try:
                ASTRA_CORE.increment(
                    "research_timeouts"
                )
            except Exception:
                pass

            await astra98_safe_reply(
                message,
                "⏱ NEAI ASTRA 9.8\n"
                "Исследование превысило временной лимит. "
                "Попробуй быстрый режим или повтори запрос позже."
            )

            await astra98_safe_edit(
                status_message,
                "Исследование остановлено по тайм-ауту."
            )

        except asyncio.CancelledError:

            await astra98_safe_reply(
                message,
                "Исследование отменено."
            )

            await astra98_safe_edit(
                status_message,
                "Задача отменена."
            )

            raise

        except Exception as exc:

            ASTRA98_FINAL_LOG.error(
                "Research handler error: %s\n%s",
                exc,
                traceback.format_exc()
            )

            try:
                ASTRA_CORE.error(
                    "astra98_research_handler",
                    traceback.format_exc()
                )
            except Exception:
                pass

            await astra98_safe_reply(
                message,
                "⚠️ NEAI ASTRA 9.8\n"
                "Возникла ошибка при исследовании:\n"
                + str(exc)[:1200]
            )

            await astra98_safe_edit(
                status_message,
                "Исследование завершилось с ошибкой. "
                "Подробности отправлены отдельным сообщением."
            )


# ------------------------------------------------------------
# 7. FINAL METHOD REGISTRATION
# ------------------------------------------------------------

if "AstraTelegramBot" in globals():

    AstraTelegramBot.run_research = (
        astra98_telegram_run_research
    )

    ASTRA98_FINAL_LOG.info(
        "AstraTelegramBot.run_research patched to 9.8"
    )

else:
    ASTRA98_FINAL_LOG.critical(
        "AstraTelegramBot class not found"
    )


# ------------------------------------------------------------
# 8. VERSION AND FINAL STATUS
# ------------------------------------------------------------

try:
    AstraConfig.VERSION = (
        "9.8 FIXED INTELLIGENCE"
    )
except Exception:
    ASTRA98_FINAL_LOG.exception(
        "Could not update AstraConfig.VERSION"
    )


def astra98_final_status():
    return {
        "version": "9.8 FIXED INTELLIGENCE",
        "response_core": callable(
            globals().get("astra98_deliver_final_report")
        ),
        "search_engine": callable(
            globals().get("astra98_search_fanout")
        ),
        "provider_recovery": callable(
            globals().get("astra98_recover_search")
        ),
        "source_intelligence": callable(
            globals().get("astra98_source_intelligence")
        ),
        "truth_engine": callable(
            globals().get("astra98_build_truth_report")
        ),
        "genesis_database": (
            globals().get("ASTRA98_GENESIS") is not None
        ),
        "diagnostics": callable(
            globals().get("astra98_run_diagnostics")
        ),
        "telegram_integration": (
            getattr(
                globals().get("AstraTelegramBot"),
                "run_research",
                None
            ) is astra98_telegram_run_research
        )
    }


ASTRA98_FINAL_LOG.info(
    "NEAI ASTRA 9.8 FINAL INTEGRATION LOADED: %s",
    astra98_final_status()
)
