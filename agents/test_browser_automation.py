#!/usr/bin/env python3
"""
Quick test of browser automation functionality.
Run this to verify the n1 browser agent works.
"""

import asyncio
import sys
from pathlib import Path

# Add app to path
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / "app" / ".env")

from app.browser_service import browser_service


async def test_browser_automation():
    """Test browser automation with a simple task."""
    print("="*60)
    print("Testing Browser Automation with n1 API")
    print("="*60)
    
    try:
        # Start browser
        print("\n1. Starting browser...")
        await browser_service.start()
        print("   ✓ Browser started")
        
        # Navigate to Google
        print("\n2. Navigating to Google...")
        await browser_service.page.goto("https://www.google.com", wait_until="networkidle")
        print(f"   ✓ At: {browser_service.page.url}")
        
        # Run automation task
        print("\n3. Running task: 'Search for Yutori'")
        result = await browser_service.run_task(
            task="Search for Yutori on Google",
            max_steps=5
        )
        
        print("\n4. Results:")
        print(f"   Success: {result['success']}")
        print(f"   Steps taken: {len(result['steps'])}")
        print(f"   Final URL: {result['final_url']}")
        
        if result['steps']:
            print("\n   Actions performed:")
            for step in result['steps']:
                print(f"     Step {step['step']}: {step['action']}")
                reasoning = step.get('reasoning') or 'No reasoning provided'
                print(f"       → {reasoning[:80]}...")
        
        # Keep browser open
        print("\n5. Browser will stay open for 10 seconds so you can see the result...")
        await asyncio.sleep(10)
        
        print("\n✓ Test complete!")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        print("\n6. Closing browser...")
        await browser_service.stop()
        print("   ✓ Browser closed")


if __name__ == "__main__":
    asyncio.run(test_browser_automation())
