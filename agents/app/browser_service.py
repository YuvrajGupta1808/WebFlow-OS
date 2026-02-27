"""
Browser automation service using Playwright and n1 API.
Manages a persistent browser instance that can be controlled by the chat agent.
"""

import asyncio
import base64
import json
import logging
from typing import Optional, Dict, Any
from playwright.async_api import async_playwright, Browser, Page, Playwright

from app.chat_agent.n1_browser_agent import N1BrowserAgent

logger = logging.getLogger(__name__)


class BrowserService:
    """Manages browser automation with n1 API."""
    
    def __init__(self):
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self.n1_agent: Optional[N1BrowserAgent] = None
        self.viewport_width = 1280
        self.viewport_height = 800
        self._lock = asyncio.Lock()
        self._running = False
    
    async def start(self):
        """Start the browser service."""
        if self._running:
            logger.warning("Browser service already running")
            return
        
        try:
            logger.info("Starting browser service...")
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(
                headless=False,
                args=['--start-maximized']
            )
            self.page = await self.browser.new_page(
                viewport={"width": self.viewport_width, "height": self.viewport_height}
            )
            self.n1_agent = N1BrowserAgent()
            self._running = True
            logger.info(f"Browser service started ({self.viewport_width}x{self.viewport_height})")
        except Exception as e:
            logger.error(f"Failed to start browser service: {e}")
            raise
    
    async def stop(self):
        """Stop the browser service."""
        if not self._running:
            return
        
        try:
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
            self._running = False
            logger.info("Browser service stopped")
        except Exception as e:
            logger.error(f"Error stopping browser service: {e}")
    
    async def take_screenshot(self) -> str:
        """Take screenshot and return as base64."""
        if not self.page:
            raise RuntimeError("Browser not started")
        
        screenshot_bytes = await self.page.screenshot(type="png")
        return base64.b64encode(screenshot_bytes).decode("utf-8")
    
    def convert_coordinates(self, rel_x: int, rel_y: int) -> tuple[int, int]:
        """Convert n1's 1000x1000 relative coordinates to absolute."""
        abs_x = int((rel_x / 1000) * self.viewport_width)
        abs_y = int((rel_y / 1000) * self.viewport_height)
        return abs_x, abs_y
    
    async def execute_action(self, action: Dict[str, Any]):
        """Execute a predicted action in the browser."""
        if not self.page:
            raise RuntimeError("Browser not started")
        
        name = action["name"]
        args = action["arguments"]
        
        logger.info(f"Executing action: {name}({json.dumps(args)})")
        
        try:
            if name == "left_click":
                x, y = self.convert_coordinates(args["coordinates"][0], args["coordinates"][1])
                await self.page.mouse.click(x, y)
            
            elif name == "double_click":
                x, y = self.convert_coordinates(args["coordinates"][0], args["coordinates"][1])
                await self.page.mouse.dblclick(x, y)
            
            elif name == "right_click":
                x, y = self.convert_coordinates(args["coordinates"][0], args["coordinates"][1])
                await self.page.mouse.click(x, y, button="right")
            
            elif name == "type":
                text = args["text"]
                if args.get("clear_before_typing"):
                    await self.page.keyboard.press("Control+A")
                    await self.page.keyboard.press("Backspace")
                await self.page.keyboard.type(text, delay=50)
                if args.get("press_enter_after"):
                    await self.page.keyboard.press("Enter")
            
            elif name == "key_press":
                await self.page.keyboard.press(args["key_comb"])
            
            elif name == "scroll":
                x, y = self.convert_coordinates(args["coordinates"][0], args["coordinates"][1])
                direction = args["direction"]
                amount = args["amount"]
                scroll_pixels = int((self.viewport_height * 0.1) * amount)
                
                if direction == "down":
                    await self.page.mouse.wheel(0, scroll_pixels)
                elif direction == "up":
                    await self.page.mouse.wheel(0, -scroll_pixels)
                elif direction == "right":
                    await self.page.mouse.wheel(scroll_pixels, 0)
                elif direction == "left":
                    await self.page.mouse.wheel(-scroll_pixels, 0)
            
            elif name == "hover":
                x, y = self.convert_coordinates(args["coordinates"][0], args["coordinates"][1])
                await self.page.mouse.move(x, y)
            
            elif name == "drag":
                start_x, start_y = self.convert_coordinates(
                    args["start_coordinates"][0], args["start_coordinates"][1]
                )
                end_x, end_y = self.convert_coordinates(
                    args["coordinates"][0], args["coordinates"][1]
                )
                await self.page.mouse.move(start_x, start_y)
                await self.page.mouse.down()
                await self.page.mouse.move(end_x, end_y)
                await self.page.mouse.up()
            
            elif name == "goto_url":
                await self.page.goto(args["url"], wait_until="networkidle")
            
            elif name == "go_back":
                await self.page.go_back(wait_until="networkidle")
            
            elif name == "refresh":
                await self.page.reload(wait_until="networkidle")
            
            elif name == "wait":
                await asyncio.sleep(2)
            
            else:
                logger.warning(f"Unknown action: {name}")
            
            await asyncio.sleep(0.5)
            
        except Exception as e:
            logger.error(f"Error executing action {name}: {e}")
            raise
    
    async def run_task(self, task: str, max_steps: int = 10) -> Dict[str, Any]:
        """
        Run a complete automation task.
        
        Args:
            task: Natural language description of what to do
            max_steps: Maximum number of steps to execute
            
        Returns:
            Dictionary with results including steps taken and final state
        """
        async with self._lock:
            if not self._running:
                await self.start()
            
            logger.info(f"Running task: {task}")
            
            # Reset n1 conversation for new task
            self.n1_agent.reset_conversation()
            
            steps_taken = []
            
            for step in range(1, max_steps + 1):
                logger.info(f"Step {step}/{max_steps}")
                
                # Take screenshot
                screenshot = await self.take_screenshot()
                current_url = self.page.url
                
                # Get n1 prediction
                result = self.n1_agent.predict_action(
                    task=task,
                    screenshot_base64=screenshot,
                    current_url=current_url
                )
                
                reasoning = result.get("reasoning", "")
                tool_calls = result.get("tool_calls", [])
                
                logger.info(f"n1 reasoning: {reasoning}")
                
                # Check if done
                if not tool_calls:
                    logger.info("Task complete - no more actions")
                    return {
                        "success": True,
                        "steps": steps_taken,
                        "final_url": current_url,
                        "message": "Task completed successfully"
                    }
                
                # Execute actions
                for action in tool_calls:
                    try:
                        await self.execute_action(action)
                        
                        steps_taken.append({
                            "step": step,
                            "action": action["name"],
                            "arguments": action["arguments"],
                            "reasoning": reasoning
                        })
                        
                        # Update n1 with result
                        new_screenshot = await self.take_screenshot()
                        self.n1_agent.add_tool_result(
                            tool_call_id=action["id"],
                            current_url=self.page.url,
                            screenshot_base64=new_screenshot
                        )
                        
                    except Exception as e:
                        logger.error(f"Action failed: {e}")
                        return {
                            "success": False,
                            "steps": steps_taken,
                            "final_url": self.page.url,
                            "error": str(e)
                        }
            
            return {
                "success": False,
                "steps": steps_taken,
                "final_url": self.page.url,
                "message": f"Reached max steps ({max_steps})"
            }
    
    async def get_current_state(self) -> Dict[str, Any]:
        """Get current browser state."""
        if not self.page:
            return {"running": False}
        
        return {
            "running": self._running,
            "url": self.page.url,
            "title": await self.page.title()
        }


# Global browser service instance
browser_service = BrowserService()
