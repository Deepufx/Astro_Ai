
import asyncio
import os
from datetime import date, timedelta

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Load environment variables
load_dotenv()

app = FastAPI(title="AstroAgent API", version="1.1")

# Frontend CORS
origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

NASA_KEY = os.getenv("NASA_API_KEY", "").strip() or "DEMO_KEY"


class ResearchRequest(BaseModel):
    topic: str = Field(min_length=5, max_length=500)
    depth: str = Field(
        default="standard",
        pattern="^(quick|standard|deep)$"
    )


async def nasa_request(url, params):
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url, params=params)

        if response.is_error:
            print("NASA API status:", response.status_code)
            print("NASA API response:", response.text[:1000])

            if response.status_code == 429:
                raise HTTPException(
                    status_code=503,
                    detail="NASA API rate limit reached. Try again later or configure your own NASA API key."
                )

            raise HTTPException(
                status_code=502,
                detail=f"NASA API returned HTTP {response.status_code}"
            )

        return response.json()

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="NASA API request timed out."
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to NASA API. Check your internet connection."
        )


@app.get("/")
async def root():
    return {
        "project": "AstroAgent",
        "backend": "FastAPI",
        "status": "online"
    }


@app.get("/api/health")
async def health():
    return {
        "status": "online",
        "service": "AstroAgent API"
    }


@app.get("/api/apod")
async def apod():
    data = await nasa_request(
        "https://api.nasa.gov/planetary/apod",
        {"api_key": NASA_KEY}
    )

    return {
        key: data.get(key)
        for key in [
            "title",
            "date",
            "explanation",
            "url",
            "hdurl",
            "media_type",
            "copyright"
        ]
    }


@app.get("/api/asteroids")
async def asteroids():
    start = date.today()
    end = start + timedelta(days=6)

    data = await nasa_request(
        "https://api.nasa.gov/neo/rest/v1/feed",
        {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "api_key": NASA_KEY
        }
    )

    items = []

    for day in data.get("near_earth_objects", {}).values():
        for asteroid in day:
            approach = (
                asteroid.get("close_approach_data") or [{}]
            )[0]

            diameter = asteroid.get(
                "estimated_diameter", {}
            ).get("meters", {})

            items.append({
                "id": asteroid.get("id"),
                "name": asteroid.get("name"),
                "date": approach.get("close_approach_date"),
                "miss_distance_km": approach.get(
                    "miss_distance", {}
                ).get("kilometers"),
                "velocity_kph": approach.get(
                    "relative_velocity", {}
                ).get("kilometers_per_hour"),
                "potentially_hazardous": asteroid.get(
                    "is_potentially_hazardous_asteroid", False
                ),
                "diameter_min_m": diameter.get(
                    "estimated_diameter_min"
                ),
                "diameter_max_m": diameter.get(
                    "estimated_diameter_max"
                ),
                "nasa_url": asteroid.get("nasa_jpl_url")
            })

    items.sort(
        key=lambda item: float(
            item["miss_distance_km"] or 1e30
        )
    )

    return {
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "count": len(items),
        "asteroids": items[:30]
    }


@app.post("/api/research")
async def research(body: ResearchRequest):
    key = os.getenv("GEMINI_API_KEY", "").strip()

    if not key:
        raise HTTPException(
            status_code=503,
            detail="Gemini API key is missing. Configure GEMINI_API_KEY in backend/.env."
        )

    try:
        from google import genai
        from google.genai import errors as genai_errors

        context = ""
        tavily_key = os.getenv("TAVILY_API_KEY", "").strip()

        if tavily_key:
            from tavily import TavilyClient

            results = TavilyClient(
                api_key=tavily_key
            ).search(
                query=body.topic + " space science NASA ESA",
                max_results=5
            )

            context = "\n".join(
                f"- {item.get('title')}: {item.get('url')}\n"
                f"{item.get('content', '')}"
                for item in results.get("results", [])
            )

        prompt = f"""
You are AstroAgent, an advanced scientific space research assistant.

Research topic: {body.topic}
Research depth: {body.depth}

Available web research:
{context or "No external web results available."}

Create a detailed Markdown research report containing:

1. Executive Summary
2. Scientific Background
3. Detailed Analysis
4. Key Findings
5. NASA and ESA Missions
6. Recent Discoveries (only if supported by sources)
7. Applications
8. Open Research Questions
9. Scientific Limitations
10. Conclusion
11. Sources

Requirements:
- Be scientifically accurate.
- Separate established facts from hypotheses.
- Never invent citations, statistics or discoveries.
- Cite only URLs supplied in the retrieved context.
- Clearly disclose when external web research is unavailable.
"""

        client = genai.Client(api_key=key)

        model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        attempt = 0
        while True:
            try:
                result = client.models.generate_content(
                    model=model,
                    contents=prompt
                )
                break
            except genai_errors.ServerError as error:
                if error.status != "UNAVAILABLE":
                    raise
                if attempt:
                    raise HTTPException(
                        status_code=503,
                        detail=(
                            "Gemini is temporarily experiencing high demand. "
                            "Please retry in a few seconds."
                        )
                    ) from error
                attempt += 1
                await asyncio.sleep(1)

        return {
            "topic": body.topic,
            "depth": body.depth,
            "report": result.text or "No report returned.",
            "web_search_enabled": bool(tavily_key)
        }

    except HTTPException:
        raise

    except genai_errors.ClientError as error:
        details = error.details
        provider_error = (
            details.get("error", {})
            if isinstance(details, dict)
            else {}
        )
        reasons = {
            item.get("reason")
            for item in provider_error.get("details", [])
            if isinstance(item, dict)
        }

        if "API_KEY_INVALID" in reasons:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Gemini rejected GEMINI_API_KEY. Replace it with a valid "
                    "Gemini API key in backend/.env and restart the backend."
                )
            ) from error

        print("Research error:", str(error))
        raise HTTPException(
            status_code=502,
            detail="AI research failed. Check your Gemini API key, model availability and backend logs."
        ) from error

    except Exception as error:
        print("Research error:", str(error))

        raise HTTPException(
            status_code=502,
            detail="AI research failed. Check your Gemini API key, model availability and backend logs."
        )
 