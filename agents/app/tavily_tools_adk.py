"""
Tavily API tools for Google ADK agents.
These are plain async functions compatible with Google ADK's Agent class.
"""

import os
import json
import logging
import uuid
import httpx
from datetime import datetime
from typing import Optional, List

logger = logging.getLogger(__name__)

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")
TAVILY_BASE_URL = "https://api.tavily.com"


async def tavily_search(
    query: str,
    search_depth: str = "basic",
    max_results: int = 5,
    include_answer: bool = True,
    include_raw_content: bool = False,
    include_images: bool = False,
    topic: str = "general"
) -> str:
    """
    Search the web using Tavily's AI-optimized search engine.
    
    This tool performs intelligent web searches optimized for AI agents,
    returning relevant, filtered results with optional AI-generated answers.
    
    Args:
        query: The search query to execute
        search_depth: Search quality - "basic" (fast), "advanced" (detailed), "fast", or "ultra-fast"
        max_results: Maximum number of results to return (1-20, default: 5)
        include_answer: Include an AI-generated answer to the query
        include_raw_content: Include full cleaned content from each result
        include_images: Also perform image search
        topic: Category - "general", "news", or "finance"
        
    Returns:
        JSON string with search results, answer, and metadata
    """
    from app.tool_tracker import track_tool_call
    
    call_id = str(uuid.uuid4())
    
    # Track tool call start
    track_tool_call({
        "id": call_id,
        "name": "tavily_search",
        "arguments": json.dumps({"query": query, "search_depth": search_depth}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{TAVILY_BASE_URL}/search",
                headers={
                    "Authorization": f"Bearer {TAVILY_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "query": query,
                    "search_depth": search_depth,
                    "max_results": max_results,
                    "include_answer": include_answer,
                    "include_raw_content": include_raw_content,
                    "include_images": include_images,
                    "topic": topic
                },
                timeout=60.0
            )
            
            if response.status_code == 200:
                data = response.json()
                
                # Format results for voice agent
                formatted_results = {
                    "success": True,
                    "query": data.get("query"),
                    "answer": data.get("answer"),
                    "results": [
                        {
                            "title": r.get("title"),
                            "url": r.get("url"),
                            "content": r.get("content"),
                            "score": r.get("score")
                        }
                        for r in data.get("results", [])
                    ],
                    "images": data.get("images", []),
                    "response_time": data.get("response_time")
                }
                
                result_msg = json.dumps(formatted_results, indent=2)
                
                track_tool_call({
                    "id": call_id,
                    "name": "tavily_search",
                    "arguments": json.dumps({"query": query}),
                    "output": result_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "completed"
                })
                
                return result_msg
            else:
                error_msg = f"API error: {response.status_code} - {response.text}"
                track_tool_call({
                    "id": call_id,
                    "name": "tavily_search",
                    "arguments": json.dumps({"query": query}),
                    "output": error_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "error"
                })
                return json.dumps({"success": False, "error": error_msg})
                
    except Exception as e:
        error_msg = f"Search failed: {str(e)}"
        track_tool_call({
            "id": call_id,
            "name": "tavily_search",
            "arguments": json.dumps({"query": query}),
            "output": error_msg,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        return json.dumps({"success": False, "error": error_msg})


async def tavily_extract(
    urls: List[str],
    query: Optional[str] = None,
    chunks_per_source: int = 3,
    extract_depth: str = "basic",
    include_images: bool = False,
    format: str = "markdown"
) -> str:
    """
    Extract and parse content from one or more web pages.
    
    This tool retrieves clean, structured content from URLs, optimized for AI processing.
    When a query is provided, content is reranked by relevance.
    
    Args:
        urls: List of URLs to extract content from (max 20)
        query: Optional query to rerank extracted chunks by relevance
        chunks_per_source: Number of relevant chunks per source (1-5, default: 3)
        extract_depth: "basic" (fast) or "advanced" (more thorough)
        include_images: Include images extracted from the pages
        format: "markdown" or "text"
        
    Returns:
        JSON string with extracted content from each URL
    """
    from app.tool_tracker import track_tool_call
    
    call_id = str(uuid.uuid4())
    
    # Track tool call start
    track_tool_call({
        "id": call_id,
        "name": "tavily_extract",
        "arguments": json.dumps({"urls": urls, "query": query}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        # Prepare request payload
        payload = {
            "urls": urls if isinstance(urls, list) else [urls],
            "extract_depth": extract_depth,
            "include_images": include_images,
            "format": format
        }
        
        if query:
            payload["query"] = query
            payload["chunks_per_source"] = chunks_per_source
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{TAVILY_BASE_URL}/extract",
                headers={
                    "Authorization": f"Bearer {TAVILY_API_KEY}",
                    "Content-Type": "application/json"
                },
                json=payload,
                timeout=60.0
            )
            
            if response.status_code == 200:
                data = response.json()
                
                # Format results
                formatted_results = {
                    "success": True,
                    "results": [
                        {
                            "url": r.get("url"),
                            "content": r.get("raw_content"),
                            "images": r.get("images", [])
                        }
                        for r in data.get("results", [])
                    ],
                    "failed_results": data.get("failed_results", []),
                    "response_time": data.get("response_time")
                }
                
                result_msg = json.dumps(formatted_results, indent=2)
                
                track_tool_call({
                    "id": call_id,
                    "name": "tavily_extract",
                    "arguments": json.dumps({"urls": urls}),
                    "output": result_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "completed"
                })
                
                return result_msg
            else:
                error_msg = f"API error: {response.status_code} - {response.text}"
                track_tool_call({
                    "id": call_id,
                    "name": "tavily_extract",
                    "arguments": json.dumps({"urls": urls}),
                    "output": error_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "error"
                })
                return json.dumps({"success": False, "error": error_msg})
                
    except Exception as e:
        error_msg = f"Extract failed: {str(e)}"
        track_tool_call({
            "id": call_id,
            "name": "tavily_extract",
            "arguments": json.dumps({"urls": urls}),
            "output": error_msg,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        return json.dumps({"success": False, "error": error_msg})


async def tavily_crawl(
    url: str,
    instructions: Optional[str] = None,
    max_depth: int = 1,
    max_breadth: int = 20,
    limit: int = 50,
    chunks_per_source: int = 3,
    extract_depth: str = "basic",
    include_images: bool = False,
    format: str = "markdown"
) -> str:
    """
    Crawl a website starting from a base URL, exploring multiple pages.
    
    This tool performs graph-based website traversal, following links and extracting
    content from multiple pages. Use instructions to guide what pages to find.
    
    Args:
        url: Root URL to begin crawling from
        instructions: Natural language instructions for what to find (e.g., "Find all Python SDK pages")
        max_depth: How far from base URL to explore (1-5, default: 1)
        max_breadth: Max links to follow per page (1-500, default: 20)
        limit: Total number of pages to process (1+, default: 50)
        chunks_per_source: Relevant chunks per page when instructions provided (1-5)
        extract_depth: "basic" (fast) or "advanced" (thorough)
        include_images: Include images from crawled pages
        format: "markdown" or "text"
        
    Returns:
        JSON string with content from all crawled pages
    """
    from app.tool_tracker import track_tool_call
    
    call_id = str(uuid.uuid4())
    
    # Track tool call start
    track_tool_call({
        "id": call_id,
        "name": "tavily_crawl",
        "arguments": json.dumps({"url": url, "instructions": instructions}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        # Prepare request payload
        payload = {
            "url": url,
            "max_depth": max_depth,
            "max_breadth": max_breadth,
            "limit": limit,
            "extract_depth": extract_depth,
            "include_images": include_images,
            "format": format
        }
        
        if instructions:
            payload["instructions"] = instructions
            payload["chunks_per_source"] = chunks_per_source
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{TAVILY_BASE_URL}/crawl",
                headers={
                    "Authorization": f"Bearer {TAVILY_API_KEY}",
                    "Content-Type": "application/json"
                },
                json=payload,
                timeout=150.0  # Crawl can take longer
            )
            
            if response.status_code == 200:
                data = response.json()
                
                # Format results
                formatted_results = {
                    "success": True,
                    "base_url": data.get("base_url"),
                    "pages_crawled": len(data.get("results", [])),
                    "results": [
                        {
                            "url": r.get("url"),
                            "content": r.get("raw_content")[:500] + "..." if len(r.get("raw_content", "")) > 500 else r.get("raw_content"),
                            "has_images": len(r.get("images", [])) > 0
                        }
                        for r in data.get("results", [])
                    ],
                    "response_time": data.get("response_time")
                }
                
                result_msg = json.dumps(formatted_results, indent=2)
                
                track_tool_call({
                    "id": call_id,
                    "name": "tavily_crawl",
                    "arguments": json.dumps({"url": url, "instructions": instructions}),
                    "output": result_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "completed"
                })
                
                return result_msg
            else:
                error_msg = f"API error: {response.status_code} - {response.text}"
                track_tool_call({
                    "id": call_id,
                    "name": "tavily_crawl",
                    "arguments": json.dumps({"url": url}),
                    "output": error_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "error"
                })
                return json.dumps({"success": False, "error": error_msg})
                
    except Exception as e:
        error_msg = f"Crawl failed: {str(e)}"
        track_tool_call({
            "id": call_id,
            "name": "tavily_crawl",
            "arguments": json.dumps({"url": url}),
            "output": error_msg,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        return json.dumps({"success": False, "error": error_msg})
