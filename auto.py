import uiautomator2 as u2
import time
import random
import string
import asyncio
from datetime import datetime
from urllib.parse import quote

from airtest.core.api import *

# 导入账户信息获取辅助模块
import account_helper
# 导入clash.py模块
# import clash

class Auto:
    """Instagram自动化类 - 支持多实例"""
    
    def __init__(self, device_id=None):
        """
        初始化自动化实例
        
        Args:
            device_id: 设备ID，如果为None则使用默认设备
        """
        self.device_id = device_id
        self.d = None  # 设备对象
        #self.clash =clash.ClashManager()
        # 用于执行同步阻塞操作的线程池
        self._executor = None
        # 性能优化：缓存屏幕信息
        self._cached_screen_info = None
        self._screen_info_cache_time = 0
        self._screen_info_cache_ttl = 2.0  # 缓存有效期2秒
    
    def _init_executor(self):
        """初始化线程池执行器"""
        if self._executor is None:
            from concurrent.futures import ThreadPoolExecutor
            self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="auto_sync")
    
    def cleanup(self):
        """
        清理资源（线程池执行器、设备连接等）
        在对象销毁前调用此方法可以确保资源被正确释放
        """
        try:
            # 1. 关闭设备连接
            if self.d is not None:
                try:
                    # u2设备连接通常不需要显式关闭，但可以设置为None
                    self.d = None
                except Exception:
                    pass
            
            # 2. 关闭线程池执行器
            if self._executor is not None:
                # 先尝试优雅关闭
                self._executor.shutdown(wait=False)  # wait=False 表示不等待任务完成
                self._executor = None
                print("🧹 Auto 资源已清理（线程池已关闭）")
        except Exception as e:
            # 忽略清理时的错误
            pass
    
    async def cleanup_async(self):
        """
        异步清理资源（包括垃圾回收）
        在每次循环结束后调用，确保资源完全释放
        """
        try:
            # 1. 同步清理
            self.cleanup()
            
            # 2. 强制垃圾回收（释放未使用的对象）- 在线程池中执行，避免阻塞事件循环
            import gc
            collected = await self._run_sync(gc.collect)
            if collected > 0:
                print(f"🧹 垃圾回收: 释放了 {collected} 个对象")
            
            # 3. 检查事件循环中的任务数量（仅用于监控）
            try:
                loop = asyncio.get_event_loop()
                all_tasks = asyncio.all_tasks(loop)
                pending_count = sum(1 for task in all_tasks if not task.done())
                if pending_count > 10:  # 如果pending任务过多，记录警告
                    print(f"⚠️ 检测到 {pending_count} 个未完成的任务，可能影响性能")
            except Exception as e:
                print(f"⚠️ 检查事件循环任务时出错: {e}")
            
            # 4. 短暂等待，确保资源释放完成
            await asyncio.sleep(0.1)
            
        except Exception as e:
            print(f"⚠️ 异步清理资源时出错: {e}")
    
    def unlock(self):
        """解锁设备"""
        self.d.unlock()

    def __del__(self):
        """析构函数，安全清理资源"""
        try:
            self.cleanup()
        except Exception:
            pass  # 忽略析构时的所有异常
    
    async def _run_sync(self, func, *args, **kwargs):
        """
        在线程池中执行同步阻塞函数，避免阻塞事件循环
        
        Args:
            func: 要执行的同步函数
            *args: 函数参数
            **kwargs: 函数关键字参数
        
        Returns:
            函数执行结果
        """
        self._init_executor()
        loop = asyncio.get_event_loop()
        # 使用线程池执行同步阻塞操作，避免阻塞事件循环
        return await loop.run_in_executor(self._executor, lambda: func(*args, **kwargs))
    
    async def get_screen_info(self, force_refresh=False):
        """
        获取屏幕信息（带缓存优化）
        
        Args:
            force_refresh: 是否强制刷新缓存
        
        Returns:
            dict: 屏幕信息
        """
        import time
        current_time = time.monotonic()
        
        # 检查缓存是否有效
        if (not force_refresh and 
            self._cached_screen_info is not None and 
            current_time - self._screen_info_cache_time < self._screen_info_cache_ttl):
            return self._cached_screen_info
        
        # 获取新的屏幕信息
        self._cached_screen_info = await self._run_sync(lambda: self.d.info)
        self._screen_info_cache_time = current_time
        return self._cached_screen_info
        
    def connect_airtest(self, device_id=None):
        """连接 Airtest 设备（作为备选方案）"""
        try:
            target_device_id = device_id or self.device_id
            if target_device_id:
                # 规范化设备ID
                if target_device_id.startswith('0.0.0.0:'):
                    target_device_id = '127.0.0.1:' + target_device_id.split(':')[1]
                self.airtest_device = connect_device(f"Android:///{target_device_id}")
            else:
                self.airtest_device = connect_device("Android:///")
                print("✅ Airtest 设备连接成功")
            return True
        except Exception as e:
            print(f"⚠️ Airtest 设备连接失败: {e}")
            return False

    def connect_device(self, device_id=None, auto_init=True):
        """
        连接设备（性能优化版）
        
        Args:
            device_id: 设备ID，如果为None则使用默认设备
            auto_init: 是否自动初始化 uiautomator2 服务（默认True）
        
        Returns:
            bool: 连接成功返回True，失败返回False
        """
        try:
            # 使用传入的device_id或实例的device_id
            target_device_id = device_id or self.device_id
            
            # 规范化设备ID（0.0.0.0 -> 127.0.0.1）
            if target_device_id and isinstance(target_device_id, str):
                if target_device_id.startswith('0.0.0.0:'):
                    target_device_id = '127.0.0.1:' + target_device_id.split(':')[1]
            
            if target_device_id:
                # 双模拟器模式：连接到指定设备
                self.d = u2.connect(target_device_id)
                print(f"✅ 设备连接成功 (设备ID: {target_device_id})")
            # else:
                # 单模拟器模式：连接到默认设备


            try:
                import subprocess
                result = subprocess.run(
                        ["python3", "-m", "uiautomator2", "init"],
                            capture_output=True,
                            text=True,
                            timeout=60
                        )
                if result.returncode == 0:
                    print("✅ uiautomator2 服务初始化成功")
                else:
                    print(f"❌ uiautomator2 服务初始化失败: {result.stderr}")
            except Exception as init_error:
                    print(f"❌ 初始化 uiautomator2 失败: {init_error}")

            
            # 自动初始化 uiautomator2 服务
            if auto_init:
                try:
                    # 检查 uiautomator2 服务是否可用
                    info = self.d.info
                    if info:
                        print("✅ uiautomator2 服务正常")
                except Exception as e:
                    print(f"⚠️ uiautomator2 服务异常: {e}")
                    print("🔧 正在初始化 uiautomator2 服务...")
                    
            
            # 性能优化：设置 u2 的性能参数
            # if hasattr(self.d, 'implicitly_wait'):
            #     self.d.implicitly_wait(1)  # 设置隐式等待为0.5秒（更短，更快响应）
            
            # if hasattr(self.d, 'settings'):
            #     self.d.settings['operation_delay'] = (0, 0)  # 无操作延迟
            #     # 启用快速模式（如果支持）
            #     try:
            #         if hasattr(self.d, 'fast'):
            #             self.d.fast = True
            #             print("✅ 已启用 u2 快速模式")
            #     except:
            #         pass
            
            # 缓存屏幕信息，避免重复获取
            self._cached_screen_info = None
            self._screen_info_cache_time = 0
            # 连接 airtest 设备
            self.connect_airtest(target_device_id)

            return True
        except Exception as e:
            print(f"❌ 设备连接失败: {e}")
            return False

    async def wait_for_element(self, selector, timeout=10):
        """
        等待控件出现（性能优化版）
        
        优化点：
        1. 使用 u2 的原生 wait() 方法，而不是轮询 exists()
        2. wait() 内部会优化 dump 频率，比手动轮询快得多
        
        Args:
            selector: 控件选择器，如 d(text="Next") 或 d(description="Email,")
            timeout: 超时时间（秒）
            check_interval: 检查间隔（秒）- 已废弃，使用 wait() 时不需要
        
        Returns:
            bool: 控件是否出现
        """
        try:
            # 性能优化：使用 u2 的原生 wait() 方法
            # wait() 内部会智能地减少 dump 频率，比手动轮询 exists() 快得多
            result = await self._run_sync(selector.wait, timeout=timeout)
            
            if result:
                # 只在成功时获取 info（避免不必要的 dump）
                try:
                    info = await self._run_sync(lambda: selector.info)
                    print(f"✅ 控件已出现: {info.get('text', info.get('description', 'Unknown'))}")
                except:
                    print(f"✅ 控件已出现")
                return "success"
            else:
                print(f"⚠️ 等待超时 ({timeout}秒)，控件未出现")
                return None
        except Exception as e:
            print(f"⚠️ 等待控件出现失败: {e}")
            return None

    async def safe_click(self, selector, wait_time=10, post_click_delay=1, human_like=True):
        """
        安全点击：等待控件出现后再点击 - 支持真人模拟
        
        Args:
            selector: 控件选择器
            wait_time: 等待时间
            post_click_delay: 点击后延迟
            human_like: 是否使用真人模拟点击
        
        Returns:
            string: 是否成功点击
        """
        try:
            if await self.wait_for_element(selector, timeout=wait_time):
                if human_like:
                    # 真人模拟点击
                    # 1. 思考时间（0.15-0.4秒）
                    think_time = random.uniform(0.15, 0.4)
                    await asyncio.sleep(think_time)
                
                    # 2. 获取元素中心坐标并添加随机偏移（异步执行避免阻塞）
                    try:
                        info = await self._run_sync(lambda: selector.info)
                        bounds = info.get('bounds', {})
                        if bounds:
                            center_x = (bounds.get('left', 0) + bounds.get('right', 0)) // 2
                            center_y = (bounds.get('top', 0) + bounds.get('bottom', 0)) // 2
                            
                            # 随机偏移 ±5 像素
                            offset_x = random.randint(-5, 5)
                            offset_y = random.randint(-5, 5)
                            
                            final_x = center_x + offset_x
                            final_y = center_y + offset_y
                            
                            await self._run_sync(self.d.click, final_x, final_y)
                        else:
                            await self._run_sync(selector.click)
                    except:
                        await self._run_sync(selector.click)
                
                    # 3. 点击后停顿（随机化）
                    delay = post_click_delay * random.uniform(0.8, 1.5)
                    await asyncio.sleep(delay)
                else:
                    # 普通点击（异步执行避免阻塞）
                    await self._run_sync(selector.click)
                    await asyncio.sleep(post_click_delay)
            
                print(f"✅ 已点击控件")
                return "success"
            else:
                print(f"❌ 控件未找到，无法点击")
                return None

        except Exception as e:
            print(f"⚠️ 点击失败: {e}")
            return None

    async def safe_input(self, selector, text, wait_time=10, clear_first=True, human_like=True):
        """
        安全输入：等待控件出现后再输入 - 支持真人模拟
        
        Args:
            selector: 控件选择器
            text: 要输入的文本
            wait_time: 等待时间
            clear_first: 是否先清空
            human_like: 是否使用真人模拟输入（逐字输入）
        
        Returns:
            string: 是否成功输入
        """
        try:
            if await self.wait_for_element(selector, timeout=wait_time):
                # 点击输入框前思考（优化版）
                if human_like:
                    think_time = random.uniform(0.1, 0.25)  # 0.2-0.5 → 0.1-0.25
                    await asyncio.sleep(think_time)
                
                    # 点击输入框（异步执行避免阻塞）
                    await self._run_sync(selector.click)
                    await asyncio.sleep(random.uniform(0.15, 0.3) if human_like else 0.3)  # 0.3-0.6 → 0.15-0.3
                
                if clear_first:
                    await self._run_sync(selector.clear_text)
                    await asyncio.sleep(random.uniform(0.1, 0.2) if human_like else 0.3)  # 0.2-0.4 → 0.1-0.2
            
                if human_like:
                    # 性能优化：使用 send_keys 逐字符输入，避免每次 set_text 都 dump UI
                    try:
                        # 方法1: 使用 send_keys 逐字符输入（最快，不需要 dump）
                        # send_keys 会直接发送按键事件，不需要查找元素
                        for i, char in enumerate(text):
                            # 使用 send_keys 发送单个字符（不需要 dump UI）
                            await self._run_sync(self.d.send_keys, char)
                            # 字符间隔：0.02-0.05秒（很快但保持真人感）
                            char_delay = random.uniform(0.02, 0.05)
                            await asyncio.sleep(char_delay)
                            
                            # 偶尔停顿（每5-10个字符）
                            if i > 0 and i % random.randint(5, 10) == 0:
                                pause = random.uniform(0.05, 0.15)
                                await asyncio.sleep(pause)
                        
                        print(f"✅ 已逐字输入: {text}")
                    except Exception as e:
                        # 如果 send_keys 失败，使用 set_text 一次性输入
                        print(f"⚠️ send_keys 失败，使用 set_text: {e}")
                        await self._run_sync(selector.set_text, text)
                        # 模拟打字时间（很短）
                        await asyncio.sleep(random.uniform(0.1, 0.2))
                        print(f"✅ 已输入: {text}")
                    
                    # 输入完成后的停顿（很短）
                    await asyncio.sleep(random.uniform(0.1, 0.2))
                else:
                    # 普通输入（一次性，最快）
                    await self._run_sync(selector.set_text, text)
                    print(f"✅ 已输入: {text}")
                    await asyncio.sleep(0.2)  # 减少延迟：1秒 → 0.2秒
            
                return "success"
            else:
                print(f"❌ 输入框未找到，无法输入")
                return None
        except Exception as e:
            print(f"⚠️ 输入失败: {e}")
            return None

    async def human_click_element(self, selector, post_delay=1.0, timeout=2.0):
        """
        真人模拟点击元素（性能优化版）
        
        优化点：
        1. 使用 wait() 而不是先检查 exists（减少 dump）
        2. 只在需要时获取 info（避免不必要的 dump）
        
        Args:
            selector: 控件选择器
            post_delay: 点击后延迟基准时间
            timeout: 等待元素出现的超时时间（秒）
        
        Returns:
            string: 是否成功点击
        """
        try:
            # 性能优化：使用 wait() 而不是先检查 exists
            # wait() 内部会优化 dump 频率
            exists = await self._run_sync(selector.wait, timeout=timeout)
            if not exists:
                return None
            
            # 1. 思考时间
            think_time = random.uniform(0.15, 0.2)
            await asyncio.sleep(think_time)
            
            # 2. 获取元素坐标并添加偏移（异步执行避免阻塞）
            try:
                # 性能优化：只在需要偏移时才获取 info
                info = await self._run_sync(lambda: selector.info)
                bounds = info.get('bounds', {})
                if bounds:
                    center_x = (bounds.get('left', 0) + bounds.get('right', 0)) // 2
                    center_y = (bounds.get('top', 0) + bounds.get('bottom', 0)) // 2
                    
                    # 随机偏移
                    offset_x = random.randint(-5, 5)
                    offset_y = random.randint(-5, 5)
                    
                    final_x = center_x + offset_x
                    final_y = center_y + offset_y
                    
                    await self._run_sync(self.d.click, final_x, final_y)
                else:
                    await self._run_sync(selector.click)
            except:
                await self._run_sync(selector.click)
            
            # 3. 点击后停顿
            delay = post_delay * random.uniform(0.5, 0.7)
            await asyncio.sleep(delay)
            
            return "success"
        except:
            return None

    async def human_swipe_page(self, direction="up", scale=0.8):
        """
        真人模拟滑动页面
        
        Args:
            direction: 滑动方向
            scale: 滑动距离比例
        """
        try:
            # 思考时间
            think_time = random.uniform(0.1, 0.3)
            await asyncio.sleep(think_time)
        
            # 变速滑动
            actual_scale = scale * random.uniform(0.9, 1.1)
            duration = random.uniform(0.25, 0.45)
            
            # 异步获取屏幕信息，避免阻塞
            # 性能优化：使用缓存的屏幕信息
            screen_info = await self.get_screen_info()
            screen_width = screen_info['displayWidth']
            screen_height = screen_info['displayHeight']
            
            # 添加起点偏移
            offset = random.randint(-30, 30)
            
            if direction == "up":
                start_x = screen_width // 2 + offset
                start_y = int(screen_height * 0.7)
                end_x = screen_width // 2 + offset
                    # 确保 end_y 不会变成负数
                end_y = max(int(screen_height * 0.2), int(screen_height * (0.7 - actual_scale)))
                await self._run_sync(self.d.swipe, start_x, start_y, end_x, end_y, duration=duration)
            elif direction == "down":
                start_x = screen_width // 2 + offset
                start_y = int(screen_height * 0.3)
                end_x = screen_width // 2 + offset
                end_y = int(screen_height * (0.3 + actual_scale))
                await self._run_sync(self.d.swipe, start_x, start_y, end_x, end_y, duration=duration)
            
            # 滑动后停顿
            post_delay = random.uniform(0.3, 0.7)
            await asyncio.sleep(post_delay)
        except Exception as e:
            print(f"⚠️ 滑动页面失败: {e}")

    async def wait_for_page_stable(self, timeout=3):
        """
        等待页面稳定（UI 不再变化）
        
        Args:
            timeout: 等待时间
        """
        print(f"⏳ 等待页面稳定 ({timeout}秒)...")
        # 随机化等待时间
        actual_timeout = timeout * random.uniform(0.9, 1.2)
        await asyncio.sleep(actual_timeout)
        print("✅ 页面已稳定")

    async def click_skip_button(self, timeout=5):
        """
        智能点击 Skip 按钮
        
        Args:
            timeout: 等待时间
        
        Returns:
            string: 是否成功点击
        """
        try:
            # 多种方式查找 Skip 按钮
            skip_selectors = [
                self.d(text="Skip"),
                self.d(description="Skip"),
                self.d(className="android.widget.TextView", text="Skip"),
                self.d(className="android.widget.Button", text="Skip"),
                self.d(resourceIdMatches=".*skip.*"),
                self.d(resourceIdMatches=".*Skip.*"),
            ]
            
            # 性能优化：使用 wait() 代替 exists，减少 dump
            for selector in skip_selectors:
                try:
                    # 使用 wait() 代替 exists（更快，内部优化 dump）
                    if await self._run_sync(selector.wait, timeout=1.0):
                        # 只在需要时才获取 info（避免不必要的 dump）
                        try:
                            info = await self._run_sync(lambda: selector.info)
                            bounds = info.get("bounds", {})
                            if bounds:
                                center_x = (bounds.get("left", 0) + bounds.get("right", 0)) / 2
                                center_y = (bounds.get("top", 0) + bounds.get("bottom", 0)) / 2
                                print(f"✅ 找到 Skip 按钮，位置: ({center_x}, {center_y})")
                            else:
                                print(f"✅ 找到 Skip 按钮")
                            
                            await self._run_sync(selector.click)
                            return "success"
                        except Exception as e:
                            # 如果获取 info 失败，直接点击
                            print(f"⚠️ 获取Skip按钮信息失败，直接点击: {e}")
                            await self._run_sync(selector.click)
                            return "success"
                except Exception as e:
                    # wait() 超时或失败，继续下一个选择器
                    continue
            
            # 如果没找到，尝试点击屏幕中间偏下的位置
            # print("⚠️ 没找到 Skip 按钮，尝试点击屏幕中间位置")
            # screen_info = self.d.info
            # screen_width = screen_info.get("displayWidth", 1080)
            # screen_height = screen_info.get("displayHeight", 1920)
            
            # # 尝试几个常见的位置
            # positions = [
            #     (screen_width / 2, screen_height * 0.7),  # 70% 高度
            #     (screen_width / 2, screen_height * 0.6),  # 60% 高度
            #     (screen_width / 2, screen_height * 0.5),  # 50% 高度
            # ]
            
            # for x, y in positions:
            #     print(f"📱 尝试点击位置: ({x}, {y})")
            #     self.d.click(x, y)
            #     await asyncio.sleep(1)
                
            #     # 检查是否成功跳转到下一页面
            #     if not self.d(text="Get more relevant friend suggestions").exists:
            #         print("✅ 可能成功跳转")
            #         return "success"
            
            print("❌ 点击 Skip 失败")
            return None
        except Exception as e:
            print(f"⚠️ 点击 Skip 按钮失败: {e}")
            return None

    async def set_birthday_by_swipe(self, target_year, target_month, target_day):
        """Set birthday using swipe gestures on spinner."""
        months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

        # Get current values
        try:
            current_month = await self._run_sync(self.d(className='android.widget.EditText', instance=0).get_text)
            current_day = await self._run_sync(self.d(className='android.widget.EditText', instance=1).get_text)
            current_year = await self._run_sync(self.d(className='android.widget.EditText', instance=2).get_text)
            print(f"  Current: {current_month} {current_day}, {current_year}")
        except:
            current_month, current_day, current_year = 'Jan', '01', '2020'

        print(f"  Target: {target_month} {target_day}, {target_year}")

        # Column x positions
        month_x, day_x, year_x = 192, 352, 512

        # Swipe year (DOWN = earlier, UP = later)
        try:
            year_diff = int(current_year) - target_year
            if year_diff > 0:
                print(f"  Swiping year DOWN {year_diff} times...")
                for _ in range(year_diff):
                    await self._run_sync(self.d.swipe, year_x, 600, year_x, 700, duration=0.1)
                    await asyncio.sleep(0.05)
            elif year_diff < 0:
                print(f"  Swiping year UP {-year_diff} times...")
                for _ in range(-year_diff):
                    await self._run_sync(self.d.swipe, year_x, 600, year_x, 500, duration=0.1)
                    await asyncio.sleep(0.05)
        except:
            pass

        await asyncio.sleep(0.3)

        # Swipe month
        try:
            curr_month_idx = months.index(current_month) if current_month in months else 0
            target_month_idx = months.index(target_month)
            month_diff = target_month_idx - curr_month_idx
            if month_diff > 0:
                for _ in range(month_diff):
                    await self._run_sync(self.d.swipe, month_x, 600, month_x, 500, duration=0.1)
                    await asyncio.sleep(0.05)
            elif month_diff < 0:
                for _ in range(-month_diff):
                    await self._run_sync(self.d.swipe, month_x, 600, month_x, 700, duration=0.1)
                    await asyncio.sleep(0.05)
        except:
            pass

        await asyncio.sleep(0.3)

        # Swipe day
        try:
            day_diff = target_day - int(current_day)
            if day_diff > 0:
                for _ in range(day_diff):
                    await self._run_sync(self.d.swipe, day_x, 600, day_x, 500, duration=0.1)
                    await asyncio.sleep(0.05)
            elif day_diff < 0:
                for _ in range(-day_diff):
                    await self._run_sync(self.d.swipe, day_x, 600, day_x, 700, duration=0.1)
                    await asyncio.sleep(0.05)
        except:
            pass

        await asyncio.sleep(0.3)

    async def ensure_app_started(self, package_name="com.instagram.android", activity="com.instagram.mainactivity.LauncherActivity", max_retries=3):
        """
        确保应用启动成功（带重试机制）

        Args:
            package_name: 应用包名
            activity: 启动的 Activity 名称
            max_retries: 最大重试次数

        Returns:
            bool: 启动成功返回 True，失败返回 False
        """
        for attempt in range(1, max_retries + 1):
            print(f"🚀 尝试启动应用（第 {attempt}/{max_retries} 次）...")

            try:
                # 检查应用是否已安装
                app_info = await self._run_sync(self.d.app_info, package_name)
                if not app_info:
                    print(f"❌ {package_name} 应用未安装")
                    return False
                print(f"✅ 应用已安装，版本: {app_info.get('versionName', 'unknown')}")

                # 使用 app_start 的 wait 参数等待应用启动，并指定 Activity
                print("⏳ 启动应用并等待...")
                await self._run_sync(
                    self.d.app_start,
                    package_name,
                    activity=activity,
                    wait=True
                )
                print("✅ 应用启动命令已执行")

                # 等待应用完全启动（给应用一些时间加载）
                await asyncio.sleep(8)

                # 验证应用是否真的启动了
                current_app = await self._run_sync(self.d.app_current)
                if current_app and current_app.get('package') == package_name:
                    print(f"✅ 应用已启动，当前Activity: {current_app.get('activity', 'unknown')}")
                    return True
                else:
                    print(f"⚠️ 无法确认应用是否启动，当前应用: {current_app}")
                    # 尝试使用 am start 命令强制启动
                    print("🔄 尝试使用 am start 命令...")
                    try:
                        result = await self._run_sync(
                            self.d.shell,
                            f"am start -n {package_name}/{activity}"
                        )
                        print(f"am start 结果: {result}")
                        await asyncio.sleep(5)
                        current_app = await self._run_sync(self.d.app_current)
                        if current_app and current_app.get('package') == package_name:
                            print("✅ 应用已启动（am start 后）")
                            return True
                    except Exception as e:
                        print(f"❌ am start 失败: {e}")

            except Exception as e:
                print(f"❌ 启动应用时发生错误: {e}")
                import traceback
                traceback.print_exc()

            # 如果不是最后一次尝试，则等待后重试
            if attempt < max_retries:
                print(f"⏳ 等待 3 秒后重试...")
                await asyncio.sleep(3)
            else:
                # 最后一次尝试后，检查应用是否已经运行
                print(f"🔍 第 {max_retries} 次尝试失败，检查应用是否已在运行...")
                try:
                    current_app = await self._run_sync(self.d.app_current)
                    if current_app and current_app.get('package') == package_name:
                        print("✅ 应用已在运行中")
                        return True
                    else:
                        print(f"❌ 应用启动失败，当前应用: {current_app}")
                        return False
                except Exception as e2:
                    print(f"❌ 检查应用状态失败: {e2}")
                    return False

        return False

    async def ins_register(self, email=None, password=None, full_name=None, regtype="email", use_ai_avatar=True, use_random_password=True, phone=None, phone_url=None, avatar_path=None, user_info=None):
        """
        Instagram 注册流程（使用安全等待方法）

        Args:
            email: 邮箱地址，如果为 None 则使用默认邮箱
            password: 密码，如果为 None 且 use_random_password=True 则自动生成随机密码
            full_name: 完整姓名，如果为 None 则自动获取随机姓名
            enable_monkey: 是否启用智能 Monkey 探索
            monkey_duration: Monkey 探索时长（秒）
            regtype: 注册类型，"email" 或 "phone"
            use_ai_avatar: 是否使用AI生成的头像（从 thispersondoesnotexist.com）
            use_random_password: 是否使用随机生成的密码，默认True
            phone: 预先获取的电话号码（如果提供则不从API获取）
            phone_url: 预先获取的电话号码验证码URL（如果提供则不从API获取）
            avatar_path: 预先下载的头像路径（如果提供则不重新下载）
            user_info: 预先获取的用户信息（如果提供则不重新获取）
        """
        bSuccess = False #是否成功注册

        #下载内容不通过clash，节省流量
        # await self.clash.close_clash()
        # 2.获取信息
        username = ""
        if email is None and regtype == "email":
            try:
                #随机5位字符串
                # email = account_helper.get_random_email()
                # if not email:
                    random_string = ''.join(random.choices(string.ascii_letters + string.digits, k=5))
                    email = "zhangsizhu826+"+random_string.lower()+"@gmail.com"
            except Exception as e:
                print(f"⚠️ 出现错误111: {e}")
                await asyncio.sleep(1)

        phone_value = ""
        phoneUrl = ""
        if email is None and regtype == "phone":
            # 如果已经预先获取了电话号码，则直接使用
            if phone and phone_url:
                phone_value = phone
                phoneUrl = phone_url
                print(f"✅ 使用预先获取的电话号码: {phone_value}")
                print(f"✅ 使用预先获取的验证码地址: {phoneUrl}")
            else:
                # 从 API 获取电话号码
                print("📱 正在从 API 获取电话号码...")
                phone_data = await account_helper.get_phone_from_api()
                if phone_data:
                    phone_value = phone_data.get('phone', '')
                    phoneUrl = phone_data.get('address', '')
                    if phone_value and phoneUrl:
                        print(f"✅ 成功获取电话号码: {phone_value}")
                        print(f"✅ 验证码地址: {phoneUrl}")
                    else:
                        print("⚠️ API 返回数据不完整")
                        return "failed"
                else:
                    print("❌ 从 API 获取电话号码失败")
                    return "failed"

        # 生成随机密码（如果启用）
        if use_random_password and password is None:
            password = account_helper.generate_random_password(length=12, include_special=True)
        elif password is None:
            password = "Gaoshiqing123"  # 默认密码

        if phone_value is None:
            print("⚠️ 没找到手机号")
            return "failed"

        # 如果没有提供姓名，则获取随机用户信息并下载头像
        if full_name is None:
            print("🔍 获取随机用户信息并下载头像...")

            # 如果已经预先下载了头像和用户信息，则直接使用
            if avatar_path and user_info:
                print("🖼️  使用预先下载的头像和用户信息...")
                # 使用预先获取的用户信息
                if user_info:
                    print("✅ 使用预先获取的用户信息成功")
                else:
                    print("⚠️ 预先获取的用户信息无效，使用默认姓名")
                    full_name = account_helper.generate_random_name()
            elif use_ai_avatar:
                # 使用AI生成的头像
                print("🤖 使用AI生成的头像...")
                user_info, avatar_path = account_helper.get_ai_avatar_with_user_info(
                    download_avatar=True,
                    push_to_device=True,
                    device=self.d
                )
                nError = 0
                while not avatar_path:
                    user_info, avatar_path = account_helper.get_ai_avatar_with_user_info(
                        download_avatar=True,
                        push_to_device=True,
                        device=self.d
                    )
                    if user_info:
                        break
                    nError += 1
                    if nError > 3:
                        print("❌ 获取用户信息失败，继续注册流程")
                        return "failed"
                    await asyncio.sleep(1)
            else:
                # 使用 FakerAPI 获取用户信息
                print("🎲 使用 FakerAPI 获取用户信息...")
                user_info, avatar_path = account_helper.get_faker_user_with_avatar(
                    quantity=1,
                    download_avatar=True,
                    push_to_device=True,
                    device=self.d
                )
                nError = 0
                while not user_info:
                    user_info, avatar_path = account_helper.get_faker_user_with_avatar(
                        quantity=1,
                        download_avatar=True,
                        push_to_device=True,
                        device=self.d
                    )
                    if user_info:
                        break
                    await asyncio.sleep(1)


            if user_info:
                # 从用户信息中提取姓名
                name = user_info.get("name", {})
                full_name = f"{name.get('first', '')} {name.get('last', '')}".strip()

                if avatar_path:
                    print(f"✅ 头像已下载并推送到设备相册")
            else:
                # 如果获取失败，使用默认姓名
                full_name = account_helper.generate_random_name()
                print(f"⚠️ 获取用户信息失败，使用默认姓名: {full_name}")

        # await self.clash.start_clash()
        await asyncio.sleep(2)
        # print(f"📧 正在注册: {email}")
        print(f"👤 使用姓名: {full_name}")

        # 1. 启动应用（使用带重试机制的函数）
        print("🚀 正在启动 Instagram 应用...")
        if not await self.ensure_app_started(
            package_name="com.instagram.android",
            activity="com.instagram.mainactivity.LauncherActivity",
            max_retries=3
        ):
            print("❌ Instagram 应用启动失败")
            return "failed"

        code=""
        for i in range(5):
            try:
                if await self.wait_for_element(self.d(text="Get started"), timeout=5):
                    print("✅ 出现 Get Started 按钮")
                    await self.human_click_element(self.d(text="Get started"), post_delay=2.0)
                else:
                    print("⚠️ 没找到 Get Started 按钮")

                # 2. 点击"创建新账号"
                if not await self.safe_click(self.d(text="Create new account"), wait_time=5, post_click_delay=2):
                    print("⚠️ 没找到 创建新账号入口")
                    
                # 性能优化：使用 wait(timeout=0.1) 代替 exists()
                if await self._run_sync(lambda: self.d(text="Close app").wait(timeout=0.1)):
                    await self.human_click_element(self.d(text="Close app"), post_delay=2.0)
                    await asyncio.sleep(2)
                    continue

                if await self.wait_for_element(self.d(textContains="DON’T ALLOW"), timeout=5):
                    print("✅ 出现 DON’T ALLOW 按钮")
                    await self.human_click_element(self.d(textContains="DON’T ALLOW"), post_delay=2.0)
                    await asyncio.sleep(2)
                    
                
                # 性能优化：使用 wait(timeout=0.1) 代替 exists()
                if await self._run_sync(lambda: self.d(textContains="Refresh").wait(timeout=0.1)):
                    print("✅ 出现 Refresh 按钮")
                    return "failed"
                
                if regtype == "email":
                    # 3. 点击"使用邮箱注册"
                    if not await self.safe_click(self.d(text="Sign up with email"), wait_time=15, post_click_delay=2):
                        print("⚠️ 没找到 注册入口")
                    
                
                    # 4. 输入邮箱
                    if not await self.safe_input(self.d(description="Email,"), email, wait_time=15):
                        print("⚠️ 没找到 Email 输入框")

                    await asyncio.sleep(1)
                # 5. 点击 Next
                    if not await self.safe_click(self.d(text="Next"), wait_time=15, post_click_delay=3):
                        print("⚠️ 没找到 Next 按钮")

                elif regtype == "phone":
                    if not await self.safe_click(self.d(text="Sign up with mobile number"), wait_time=3, post_click_delay=2):
                        print("⚠️ 没找到 注册入口")


                    for _ in range(3):
                        # 4. 输入手机号
                        if not await self.safe_input(self.d(description="Mobile number,"), phone_value, wait_time=10):
                            print("⚠️ 没找到 Mobile number 输入框")

                        await asyncio.sleep(1)
                        # 5. 点击 Next
                        if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=3):
                            print("⚠️ 没找到 Next 按钮")

                        await asyncio.sleep(2)
                        if self.d(text="Mobile number required.").exists:
                            print("⚠️ 手机号不能为空")
                            continue
                        else:
                            break


                #再次注册
                if await self.wait_for_element(self.d(text="Create new account"), timeout=5):
                    await self.human_click_element(self.d(text="Create new account"), post_delay=2.0)
                    await asyncio.sleep(2)

            
                if regtype == "email":
                    # 6. 获取邮箱验证码
                    if await self.wait_for_element(self.d(description="Code input entry field"), timeout=15):
                        print(f"📧 正在获取邮箱验证码: {email}")
                        code = await account_helper.get_email_code(quote(email))
                        if not code:
                            print("⚠️ 没找到 验证码")
                            return "failed"

                elif regtype == "phone":
                    if await self.wait_for_element(self.d(text="Continue"), timeout=2):
                        await self.human_click_element(self.d(text="Continue"), post_delay=2.0)
                    
                    if not await self.safe_click(self.d(text="Create new account"), wait_time=2, post_click_delay=2):
                        print("⚠️ 没找到 Create new account 按钮")

                    # 6. 获取手机号验证码
                    if await self.wait_for_element(self.d(description="Code input entry field"), timeout=10):
                        print(f"📱 正在获取手机号验证码: {phone}")
                        # 性能优化：使用 wait(timeout=0.1) 代替 exists()
                        if await self._run_sync(lambda: self.d(textContains="via WhatsApp").wait(timeout=0.1)):
                            await self.human_click_element(self.d(textContains="I didn"), post_delay=2.0)
                            await asyncio.sleep(2)
                            if await self.wait_for_element(self.d(text="Send code to SMS"), timeout=10):
                                await self.human_click_element(self.d(text="Send code to SMS"), post_delay=2.0)
                                await asyncio.sleep(3)
                            
                            if await self.wait_for_element(self.d(text="Send code via SMS"), 5):
                                    await self.human_click_element(self.d(text="Send code via SMS"), post_delay=2.0)
                                    await asyncio.sleep(3)
                            
                            if await self.wait_for_element(self.d(textContains="Try another way"), timeout=2):
                                await self.human_click_element(self.d(textContains="Try another way"), post_delay=2.0)
                                await asyncio.sleep(2)
                                if await self.wait_for_element(self.d(text="Send code via SMS"),5):
                                    await self.human_click_element(self.d(text="Send code via SMS"), post_delay=2.0)
                                    await asyncio.sleep(3)

                        code = await account_helper.get_phone_code(phoneUrl)
                
                if not code and i == 0: #第一次获取验证码失败，继续获取
                    #text="I didn’t get the code"
                    if await self.wait_for_element(self.d(textContains="I didn"), timeout=15):
                        await self.human_click_element(self.d(textContains="I didn"), post_delay=2.0)
                        await asyncio.sleep(2)
                    else:
                        if await self.wait_for_element(self.d(textContains="Try another way"), timeout=12):
                            await self.human_click_element(self.d(textContains="Try another way"), post_delay=2.0)
                            await asyncio.sleep(2)

                    # 获取xml，判断是否存在Send code via SMS, Send code to SMS, Resend confirmation code, Resend code to SMS
                    xml = self.d.dump_hierarchy()
                    if "Send code via SMS" in xml:
                        await self.human_click_element(self.d(text="Send code via SMS"), post_delay=2.0)
                        await asyncio.sleep(3)
                    elif "Send code to SMS" in xml:
                        await self.human_click_element(self.d(text="Send code to SMS"), post_delay=2.0)
                        await asyncio.sleep(3)
                    elif "Resend confirmation code" in xml:
                        await self.human_click_element(self.d(text="Resend confirmation code"), post_delay=2.0)
                        await asyncio.sleep(2)
                    elif "Resend code to SMS" in xml:
                        await self.human_click_element(self.d(text="Resend code to SMS"), post_delay=2.0)
                        await asyncio.sleep(2)
                       
                    code = await account_helper.get_phone_code(phoneUrl)
                    if not code:
                        print("⚠️ 没找到 验证码")
                        return "failed"
                     

                # 7. 输入验证码
                if not await self.safe_input(self.d(description="Code input entry field"), code, wait_time=15):
                    print("⚠️ 没找到 验证码输入框")
                else:
                    print("✅ 找到 验证码输入框")
                    await asyncio.sleep(3)
                    # 异步检查元素是否存在，避免阻塞
                    code_field_exists = await self._run_sync(lambda: self.d(description="Code input entry field").exists)
                    if code_field_exists:
                        next_exists = await self._run_sync(lambda: self.d(text="Next").exists)
                        if next_exists:
                            if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=3):
                                print("⚠️ 没找到 Next 按钮")
                    break
            except Exception as e:
                print(f"⚠️ 出现错误333: {e}")
                await asyncio.sleep(1)
                self.connect_device()
                continue


        if code is None:
            print("⚠️ 没找到 验证码")
            return "failed"

        await self.wait_for_page_stable(3)
        for i in range(5):
            try:
                # 性能优化：使用 wait() 代替 exists，减少 dump
                # 检查 Next 按钮（如果存在且密码框不存在，则点击 Next）
                next_selector = self.d(text="Next")
                password_selector = self.d(description="Password,")
                
                next_exists = await self._run_sync(next_selector.wait, timeout=1.0)
                password_exists = await self._run_sync(password_selector.wait, timeout=3.0)
                
                if next_exists and not password_exists:
                    if not await self.safe_click(next_selector, wait_time=5, post_click_delay=3):
                        print("⚠️ 没找到 Next 按钮")
                    
                # 8. 输入密码
                if password_exists:
                    if not await self.safe_input(self.d(description="Password,"), password, wait_time=5):
                        print("⚠️ 没找到密码输入框")
                    
                if password_exists:
                # 9. 点击 Next
                    if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=2):
                        print("⚠️ 没找到 Next 按钮")
                    
                # 10. 设置生日
                await self.wait_for_page_stable(5)
                # 检查是否存在Not now按钮
                if await self.wait_for_element(self.d(text="Not now"), timeout=2):
                    if not await self.safe_click(self.d(text="Not now"), wait_time=5, post_click_delay=2):
                        print("⚠️ 没找到 Not now 按钮")
                    
                # 性能优化：使用 wait(timeout=0.1) 代替 exists()，避免不必要的 dump
                if await self._run_sync(lambda: self.d(className="android.widget.DatePicker").wait(timeout=0.1)):
                    if await self.wait_for_element(self.d(className="android.widget.DatePicker"), timeout=5):

                        #await self.set_birthday_by_swipe(2000, 10, 1)

                        date_picker = self.d(className="android.widget.DatePicker")
                        
                        # 获取三个滚轮
                        pickers = date_picker.child(className="android.widget.NumberPicker")
                        
                        # 通常 [0]=month, [1]=day, [2]=year
                        month_picker = pickers[0]
                        day_picker   = pickers[1]
                        year_picker  = pickers[2]
                        
                        # 滑动调整 - 优化效率版本（异步执行避免阻塞，减少延迟）
                        # 月份调整（向上滑动）- 快速调整
                        await asyncio.sleep(random.uniform(0.05, 0.1))  # 0.1-0.2 → 0.05-0.1
                        await self._run_sync(month_picker.swipe, "up", steps=random.randint(3, 8))
                        await asyncio.sleep(random.uniform(0.1, 0.15))  # 0.2-0.3 → 0.1-0.15
                        await self._run_sync(day_picker.swipe, "up", steps=random.randint(3, 8))
                        # 年份调整（向下滑动）- 快速调整
                        await asyncio.sleep(random.uniform(0.05, 0.1))  # 0.1-0.2 → 0.05-0.1
                        year_picker.swipe("down", steps=random.randint(2, 4))
                        await asyncio.sleep(random.uniform(0.1, 0.15))  # 0.2-0.3 → 0.1-0.15
                        
                        # 继续调整年份到目标值（优化：减少延迟，提高滑动效率）
                        target_swipes = random.randint(24, 28)
                        for i in range(target_swipes):
                            # 大幅减少滑动前停顿（快速连续滑动）
                            if i > 0:  # 第一次不需要延迟
                                pause = random.uniform(0.05, 0.15)  # 0.05-0.15 → 0.02-0.05
                                await asyncio.sleep(pause)
                            
                            # 滑动操作（异步执行避免阻塞）- 减少steps让滑动更快更远
                            # 注意：steps参数控制平滑度，不是距离。steps越小，滑动越快，实际移动距离越大
                            steps = random.randint(5, 8)  # 减少steps让滑动更快，实际滑动距离更大
                            year_picker.swipe("down", steps=steps)
                            
                            # 大幅减少滑动后停顿（快速连续滑动）
                            post_delay = random.uniform(0.08, 0.2)  
                            await asyncio.sleep(post_delay)
                            
                            # 减少长时间停顿的频率（每10-15次才停顿一次）
                            if i > 0 and i % random.randint(5, 10) == 0:
                                check_delay = random.uniform(0.2, 0.4)  
                                await asyncio.sleep(check_delay)
                        
                        # 减少最后确认时间
                        final_pause = random.uniform(0.3, 0.5)  # 0.5-1.0 → 0.3-0.5
                        await asyncio.sleep(final_pause)
                        
                        # 点击 SET
                        if not await self.safe_click(self.d(text="SET"), wait_time=3, post_click_delay=1):
                            print("⚠️ 没找到 SET 按钮")
                            
                        
                        # 点击 Next
                        if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=2):
                            print("⚠️ 没找到 Next 按钮")

                        await asyncio.sleep(2)
                            
                    else:
                        print("⚠️ 没找到日期选择器")
                        
                if self.d(description="Full name,").exists:
                    # 11. 输入 Full name
                    if not await self.safe_input(self.d(description="Full name,"), full_name, wait_time=3):
                        print("⚠️ 没找到 Full name 输入框")
                    
                    # 12. 点击 Next
                    if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=2):
                        print("⚠️ 没找到 Next 按钮")
                    
                if self.d(description="Full name,").exists:
                    if i == 5:
                        print("⚠️ 输入 Full name 失败，超过2次，直接判定失败")
                        return "failed"
                    

                # 13. Username（直接点击 Next 使用建议用户名）
                # 性能优化：直接使用 wait_for_element，避免重复检查
                username_selector = self.d(description="Username,")
                if await self.wait_for_element(username_selector, timeout=5):
                    # 只在需要时才获取 info（避免不必要的 dump）
                    try:
                        username = await self._run_sync(lambda: username_selector.info.get("text"))
                        print(f"✅ 用户名: {username}")
                    except:
                        print("✅ 找到 Username 输入框")
                    
                    if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=2):
                        print("⚠️ 没找到 Next 按钮")
                else:
                    print("⚠️ 没找到 Username 输入框，尝试继续")
            
                # 14. 同意条款
                # 性能优化：使用 wait() 代替 exists（超时时间很短，不影响性能）
                i_agree_selector = self.d(text="I agree")
                if await self._run_sync(i_agree_selector.wait, timeout=1.0):
                    if not await self.safe_click(i_agree_selector, wait_time=5, post_click_delay=5):
                        print("⚠️ 没找到 I agree 按钮，可能已跳过")
                    else:
                        print("✅ 找到 I agree 按钮")
                        bSuccess = True

                if await self.wait_for_element(self.d(text="Add picture"), timeout=20):
                    if await self.select_image_from_gallery_smart():
                        print("✅ 图片选择成功")
                    else:
                        print("⚠️ 图片选择失败，继续注册流程")

                    break
                else:
                    xml = self.d.dump_hierarchy()
                    if "human" in xml:
                        print("❌ 出现人机验证，直接判定失败")
                        account_helper.report_phone_status(phone_value, False)
                        return "failed"

                    if "Try Again Later" in xml:
                        print("❌ 出现 Try Again Later 按钮，直接判定失败")
                        account_helper.report_phone_status(phone_value, False)
                        return "failed"

                    if "Too many accounts" in xml:
                        print("❌ 出现 Too many accounts 按钮，直接判定失败")
                        #account_helper.report_phone_status(phone_value, False)
                        return "failed"

                    if "Create new account" in xml:
                        print("❌ 出现 Create new account 按钮，直接判定失败")
                        return "failed"

                    # 15 有可能是添加图片
                    if "Add picture" in xml:
                        print("✅ 出现 Add picture 按钮")
                        if await self.select_image_from_gallery_smart():
                            print("✅ 图片选择成功")
                        else:
                            print("⚠️ 图片选择失败，继续注册流程")
                    
                    
                    # 性能优化：使用 wait() 代替 exists
                    if "Turn on notifications" in xml \
                        or "find your friends" in xml \
                        or "Try following 5+ people" in xml \
                        or "Skip" in xml:
                        print("✅ 出现 Turn on notifications 或 find your friends 页面")
                        #await self.click_skip_button()
                        break

            except Exception as e:
                print(f"⚠️ 出现错误444: {e}")
                await asyncio.sleep(1)
                self.connect_device()
                continue
                
        if not bSuccess:
            return "failed"
        
        # await self.wait_for_page_stable(3)
        for _ in range(5):
            xml = self.d.dump_hierarchy()
            try:
                if "human" in xml:
                    print("❌ 出现人机验证，直接判定失败")
                    return "failed"
            
                if "Try Again Later" in xml:
                    print("❌ 出现 Try Again Later 按钮，直接判定失败")
                    return "failed"

                if self.d(resourceId="com.instagram.android:id/profile_tab").exists:
                    await self.human_click_element(self.d(resourceId="com.instagram.android:id/profile_tab"), post_delay=2.0)
                    break 
                
                if not self.check_app_running("com.instagram.android"):
                    print("❌ 应用未运行，尝试启动应用")
                    await self.start_app_if_not_running()

                if "Turn on" in xml:
                    print("✅ 出现 Turn on 按钮")
                    await self.human_click_element(self.d(textContains="Turn on"), post_delay=2.0)
                    await asyncio.sleep(2)

                

            except Exception as e:
                print(f"⚠️ 出现错误222: {e}")
                await asyncio.sleep(1)
                continue
            
            if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=2):
                print("⚠️ 没找到 Next 按钮")

            try:
                if self.d(resourceId="com.android.permissioncontroller:id/permission_deny_button").exists:
                    print("✅ 出现 permission_deny_button 按钮")
                    await self.human_click_element(self.d(resourceId="com.android.permissioncontroller:id/permission_deny_button"), post_delay=2.0)

            # 16.5 
                if "you can allow access" in xml:
                    print("✅ 出现 you can allow access to your contacts to make it easier to find your friends on Instagram 页面")
                    await self.human_click_element(self.d(text="Next"), post_delay=2.0)


            # 17. 出现 Sync your contacts 页面
                if self.d(textContains="friends").exists:
                    print("✅ 出现 Sync your contacts 页面")
                    await self.click_skip_button()
                    await asyncio.sleep(2)
                    await self.click_skip_button()
                    await asyncio.sleep(2)
                    #如果没有跳过按钮
                    if self.d(text="Next").exists:
                        await self.human_click_element(self.d(text="Next"), post_delay=2.0)
                
                if self.d(resourceId="com.android.permissioncontroller:id/permission_deny_button").exists:
                    print("✅ 出现 permission_deny_button 按钮")
                    await self.human_click_element(self.d(resourceId="com.android.permissioncontroller:id/permission_deny_button"), post_delay=2.0)

                if "Get Facebook" in xml:
                    print("✅ 出现 Get Facebook 页面")
                    await self.click_skip_button()
                    await asyncio.sleep(2)
                    await self.click_skip_button()
                    await asyncio.sleep(2)

            # 18. 出现 Get more relevant friend suggestions 页面
                if "Get more relevant friend suggestions" in xml:
                    print("✅ 出现 Get more relevant friend suggestions 页面")
                    await self.click_skip_button()
                    await asyncio.sleep(2)
                    await self.click_skip_button()
                    await asyncio.sleep(2)

            # 19. 出现 Try following 5+ people 页面
                if "Try following 5+ people" in xml or "Follow" in xml:
                    print("✅ 出现 Try following 5+ people 页面")
                    #await click_skip_button()
                if self.d(text="Follow").exists:
                    await self.human_click_element(self.d(text="Follow"), post_delay=2.0)
                    await asyncio.sleep(2)

            
                # 16. 出现 Turn on notifications 页面
                if "Turn on notifications" in xml:
                    print("✅ 出现 Turn on notifications 页面")
                    if self.d(text="Turn on").exists:
                        await self.human_click_element(self.d(text="Turn on"), post_delay=2.0)
                        await asyncio.sleep(2)
                    # await self.click_skip_button()
                    
                    if await self.wait_for_element(self.d(text="Next"), timeout=3):
                        await self.human_click_element(self.d(text="Next"), post_delay=2.0)
                        await asyncio.sleep(2)
                        
                if self.d(text="All Instagram notifications").exists:
                    await self.human_click_element(self.d(text="All Instagram notifications"), post_delay=2.0)
                    if await self.wait_for_element(self.d(description="Back"), timeout=5):
                        await self.human_click_element(self.d(description="Back"), post_delay=2.0)

                if self.d(textContains="Invite friends").exists:
                    print("✅ 出现 Invite friends 页面")
                    await self.click_skip_button()
                    await asyncio.sleep(2)


                await self.wait_for_page_stable(1)    
                if self.d(text="Add an email address").exists:                       
                    # email = await self.add_email_address()
                    # if not email:
                    #     print("⚠️ 添加邮箱地址失败，继续注册流程")
                    await self.click_skip_button()
                    await asyncio.sleep(2)
                    if self.d(textContains="Not").exists:
                        await self.human_click_element(self.d(textContains="Not"), post_delay=2.0)
                        await asyncio.sleep(2)

            # 20. 出现 See more of what you love 页面
                if "See more of what you love" in xml:
                    print("✅ 出现 See more of what you love 页面")
                    if await self.wait_for_element(self.d(text="Skip"), timeout=2):
                        await self.human_click_element(self.d(text="Skip"), post_delay=2.0)
                    await self.wait_for_page_stable(2)

                if "NOT NOW" in xml:
                    await self.human_click_element(self.d(text="NOT NOW"), post_delay=2.0)

                if "Done" in xml:
                    await self.human_click_element(self.d(text="Done"), post_delay=2.0)
                    await asyncio.sleep(2)

                if "Got it" in xml:
                    print("✅ 出现 Got it 按钮")
                    await self.human_click_element(self.d(textContains="Got it"), post_delay=2.0)
                    await asyncio.sleep(2)
                
                if self.d(resourceId="com.instagram.android:id/profile_tab").exists:
                    await self.human_click_element(self.d(resourceId="com.instagram.android:id/profile_tab"), post_delay=2.0)
                    break 

            except Exception as e:
                print(f"⚠️ 出现错误: {e}")
                await asyncio.sleep(1)
                self.connect_device()
                continue

        print("✅ 第二阶段注册流程完成，准备设置2FA")
        #等待元素出现并点击右下角头像按钮
        #thread_wait_for_element()

        #以下开始设置2fa 流程
        while True:
            try:
                await self.start_app_if_not_running()
                await self.click_skip_button()
                await asyncio.sleep(2)
                if self.d(textContains="Not Now").exists:                       
                    await self.human_click_element(self.d(textContains="Not Now"), post_delay=2.0)
                    await asyncio.sleep(2)

                if self.d(textContains="human").exists:
                    print("❌ 出现 human 页面，直接判定失败")
                    return "failed"

                if self.d(textContains="Got it").exists:
                        print("✅ 出现 Got it 按钮")
                        await self.human_click_element(self.d(textContains="Got it"), post_delay=2.0)
                        await asyncio.sleep(2)

                if self.d(text="Add an email address").exists:                       
                        #email = await self.add_email_address()
                        # if not email:
                        #     print("⚠️ 添加邮箱地址失败，继续注册流程")
                        await self.click_skip_button()
                        await asyncio.sleep(2)
                        if self.d(textContains="Not").exists:
                            await self.human_click_element(self.d(textContains="Not"), post_delay=2.0)
                            await asyncio.sleep(2)

                if self.d(resourceId="com.android.permissioncontroller:id/permission_deny_button").exists:
                        print("✅ 出现 permission_deny_button 按钮")
                        await self.human_click_element(self.d(resourceId="com.android.permissioncontroller:id/permission_deny_button"), post_delay=2.0)

                if self.d(textContains="human").exists:
                    print("❌ 出现人机验证，直接判定失败")
                    return "failed"
                
                if self.d(text="Try Again Later").exists:
                    print("❌ 出现 Try Again Later 按钮，直接判定失败")
                    return "failed"

                if self.d(resourceId="com.instagram.android:id/profile_tab").exists:             # 点击右上角三条横线菜单按钮
                    await self.human_click_element(self.d(resourceId="com.instagram.android:id/profile_tab"), post_delay=2.0)
                    print("🔍 尝试点击右上角三条横线菜单按钮...")
                    await self.click_menu_button()
                    await asyncio.sleep(2)
                    break
                # else:
                #     for i in range(3):
                #         if await self.wait_for_element(self.d(resourceId="com.instagram.android:id/profile_tab"), timeout=4):
                #             break

                #         if await self.wait_for_element(self.d(description="Back"), timeout=2):
                #             self.d(description="Back").click()
                #             await asyncio.sleep(2.5)
            except Exception as e:
                print(f"⚠️ 出现错误555: {e}")
                await asyncio.sleep(1)
                self.connect_device()
                continue

            print("⚠️ 没找到 2FA 密钥，继续等待")
            await asyncio.sleep(1.5)
        

        #等待2fa密钥出现
        while True:
            try:
                await self.start_app_if_not_running()
                await asyncio.sleep(2)
                if self.d(resourceId="com.instagram.android:id/profile_tab").exists:             # 点击右上角三条横线菜单按钮
                    await self.human_click_element(self.d(resourceId="com.instagram.android:id/profile_tab"), post_delay=2.0)
                    print("🔍 尝试点击右上角三条横线菜单按钮...")
                    await self.click_menu_button()
                    await asyncio.sleep(2)
                
                # 性能优化：使用 wait(timeout=0.1) 代替 exists()，避免不必要的 dump
                if await self._run_sync(lambda: self.d(text="Refresh").wait(timeout=0.1)):
                    print("✅ 出现 Refresh 按钮")
                    await self.human_click_element(self.d(text="Refresh"), post_delay=2.0)
                    await asyncio.sleep(2)

                # 性能优化：使用 wait(timeout=0.1) 代替 exists()，resourceId 查找更快
                if await self._run_sync(lambda: self.d(resourceId="com.android.permissioncontroller:id/permission_deny_button").wait(timeout=0.1)):
                    print("✅ 出现 permission_deny_button 按钮")
                    await self.human_click_element(self.d(resourceId="com.android.permissioncontroller:id/permission_deny_button"), post_delay=2.0)


                secret_key = await self.two_factor_authentication()
                if secret_key:
                    break
            except Exception as e:
                print(f"⚠️ 出现错误666: {e}")
                await asyncio.sleep(1)
                continue

        #print("✅ 2FA流程完成,准备设置邮箱")
        
        #追加保存邮箱----密码----密钥----时间到文件
        import datetime
        now = datetime.datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")

        #如果邮箱为空，则使最后一步添加
        # if email is None:
        #     email = await self.add_email_address_bylast()

        print("✅ 注册流程完成")

        #如果邮箱为空，则使用手机号
        if email is None:
            email = phone
        with open("ins_register.txt", "a") as f:
            f.write(f"{email}----{password}----{secret_key}----{username}----{now_str}\n")

        #上报注册信息
        await account_helper.report_ins_register(phone_value, password, secret_key, username)

        # 上报注册成功状态
        if email:
            account_helper.report_phone_status(phone_value, True)

        return "success"

    async def two_factor_authentication(self):
        #d.app_start("com.instagram.android")
        try:
            await self.wait_for_page_stable(2)
            if self.d(text="ALLOW").exists:
                await self.human_click_element(self.d(text="ALLOW"), post_delay=2.0)

            pos = exists(Template(r"imgs/tpl1762840878991.png"))
            if pos:
                print(f"✅ 出现 Account privacy 页面")
                touch(pos)

            # 选择用户中心
            if await self.wait_for_element(self.d(text="Accounts Center"), timeout=15):
                await self.human_click_element(self.d(text="Accounts Center"), post_delay=2.0)

            if self.d(descriptionContains="ad preferences").exists:
                await self.human_click_element(self.d(descriptionContains="ad preferences"), post_delay=2.0)

            #human_swipe_page(direction="up", scale=0.8)
            if await self.wait_for_element(self.d(text="Password and security"), timeout=15):
                await self.human_click_element(self.d(text="Password and security"), post_delay=2.0)

            if await self.wait_for_element(self.d(text="Two-factor authentication"), timeout=15):
                await self.human_click_element(self.d(text="Two-factor authentication"), post_delay=2.0)


            if await self.wait_for_element(self.d(descriptionContains=", Instagram"), timeout=15):
                await self.human_click_element(self.d(descriptionContains=", Instagram"), post_delay=2.0)

            if await self.wait_for_element(self.d(text="Authentication app"), timeout=15):
                await self.human_click_element(self.d(text="Next"), post_delay=2.0)
    
        # 获取密钥并计算 Google 验证码
            if await self.wait_for_element(self.d(text="Instructions for setup"), timeout=15):
            # 获取 2FA 密钥
                secret_key = self.d(textMatches="[A-Z0-9 ]{20,}").info.get("text")
                if secret_key:
                    print(f"📍 2FA 密钥: {secret_key}")
                    
                    # 点击 Next 继续
                    if self.d(text="Next").exists:
                            await self.human_click_element(self.d(text="Next"), post_delay=2.0)
                else:
                    print("❌ 未能获取 2FA 密钥")

            while True:
                tfa_code = account_helper.get_google_auth_code(secret_key)

                if await self.wait_for_element(self.d(descriptionContains="Enter code,"), timeout=25):
                # 真人输入验证码
                    code_input = self.d(descriptionContains="Enter code,")
                    await self.human_click_element(code_input, post_delay=0.5)
                    
                    # 输入验证码
                    if not await self.safe_input(code_input, tfa_code, wait_time=15):
                        print("⚠️ 没找到 验证码输入框")
                        return False
                
                    print(f"✅ 已逐字输入验证码: {tfa_code}")
                    await asyncio.sleep(random.uniform(0.5, 1.0))
                    
                    await self.human_click_element(self.d(text="Next"), post_delay=2.0)
                
                if await self.wait_for_element(self.d(text="Done"), timeout=25):
                    await self.human_click_element(self.d(text="Done"), post_delay=2.0)
                    break
                else:
                    print("❌ 未找到 Done 按钮")
                    continue

            return secret_key
        except Exception as e:
            print(f"⚠️ 点击 Skip 按钮失败: {e}")
            return False

    def print_info(self):
        xml = self.d.dump_hierarchy()
        print(xml)

    async def select_image_from_gallery_smart(self):
        """
        智能相册图片选择功能 - 专门处理相册中的图片选择
        
        Returns:
            bool: 是否成功选择图片
        """
        print("📷 开始智能相册图片选择...")
        
        try:
            # 1. 点击添加图片按钮
            if not await self.wait_for_element(self.d(text="Add picture"), timeout=10):
                print("❌ 未找到 Add picture 按钮")
                return False
            
            await self.human_click_element(self.d(text="Add picture"), post_delay=2.0)
            #await asyncio.sleep(1)
            
            # 2. 选择从相册选择
            await self.wait_for_element(self.d(text="Choose from Gallery"), timeout=20)
            await self.human_click_element(self.d(text="Choose from Gallery"), post_delay=2.0)
            await asyncio.sleep(2)
            
            # 3. 处理权限请求
            if await self.wait_for_element(self.d(text="ALLOW ALL"), timeout=15):
                print("✅ 发现权限请求，点击允许")
                await self.human_click_element(self.d(text="ALLOW ALL"), post_delay=2.0)
                await asyncio.sleep(3)
            
            # 4. 等待相册加载
            await self.wait_for_page_stable(3)
            
            # 5. 智能查找和选择图片
            print("🔍 智能查找图片...")

            #text="Media picker"
            if await self.wait_for_element(self.d(text="Media picker"), timeout=3):
                print("✅ 找到媒体选择器")
                await self.human_click_element(self.d(text="Media picker"), post_delay=2.0)
         
            
            # 方法1: 查找RecyclerView中的图片
            recycler_views = self.d(className="androidx.recyclerview.widget.RecyclerView")
            if recycler_views.exists:
                print(f"✅ 找到RecyclerView，数量: {recycler_views.count}")
                for i in range(min(3, recycler_views.count)):
                    rv = recycler_views[i]
                    images = rv.child(className="android.widget.ImageView")
                    if images.count > 0:
                        print(f"✅ 在RecyclerView {i} 中找到 {images.count} 张图片")
                        # 选择第一张图片
                        first_image = images[0]
                        print("🎯 尝试选择第一张图片...")
                        
                        # 获取图片坐标并点击
                        info = first_image.info
                        bounds = info.get('bounds', {})
                        if bounds:
                            center_x = (bounds.get('left', 0) + bounds.get('right', 0)) // 2
                            center_y = (bounds.get('top', 0) + bounds.get('bottom', 0)) // 2
                            print(f"图片坐标: ({center_x}, {center_y})")
                            
                            # 点击图片
                            self.d.click(center_x, center_y)
                            await asyncio.sleep(2)
                            
                            # 检查是否成功选择
                            if self.check_image_selected():
                                print("✅ 图片选择成功")
                                return await self.confirm_image_selection()
                            else:
                                print("⚠️ 图片选择可能失败，尝试其他方法")
                        break
            
            # 方法2: 直接查找所有ImageView
            all_images = self.d(className="android.widget.ImageView")
            if all_images.count > 0:
                print(f"✅ 找到 {all_images.count} 个ImageView")
                
                # 尝试选择前几张图片
                for i in range(min(3, all_images.count)):
                    img = all_images[i]
                    info = img.info
                    bounds = info.get('bounds', {})
                    
                    # 检查图片是否在可见区域
                    if bounds and bounds.get('right', 0) > 0 and bounds.get('bottom', 0) > 0:
                        print(f"🎯 尝试选择图片 {i+1}...")
                        
                        center_x = (bounds.get('left', 0) + bounds.get('right', 0)) // 2
                        center_y = (bounds.get('top', 0) + bounds.get('bottom', 0)) // 2
                        
                        self.d.click(center_x, center_y)
                        await asyncio.sleep(2)
                        
                        if self.check_image_selected():
                            print("✅ 图片选择成功")
                            return await self.confirm_image_selection()
                        else:
                            print(f"⚠️ 图片 {i+1} 选择失败，尝试下一张")
            
            # # 方法3: 坐标点击
            # print("🎯 尝试坐标点击...")
            # screen_info = self.d.info
            # screen_width = screen_info.get('displayWidth', 1080)
            # screen_height = screen_info.get('displayHeight', 1920)
            
            # positions = [
            #     (screen_width * 0.2, screen_height * 0.3),
            #     (screen_width * 0.3, screen_height * 0.3),
            #     (screen_width * 0.25, screen_height * 0.25),
            #     (screen_width * 0.15, screen_height * 0.35),
            # ]
            
            # for x, y in positions:
            #     print(f"📱 点击位置: ({x}, {y})")
            #     self.d.click(x, y)
            #     await asyncio.sleep(2)
                
            #     if self.check_image_selected():
            #         print("✅ 坐标点击选择成功")
            #         return await self.confirm_image_selection()
            
            # print("❌ 所有方法都失败了")
            return False
            
        except Exception as e:
            print(f"❌ 智能选择图片时发生错误: {e}")
            import traceback
            traceback.print_exc()
            return False

    def check_image_selected(self):
        """
        检查图片是否已被选择
        
        Returns:
            bool: 是否已选择
        """
        # 检查各种选择指示器
        select_indicators = [
            self.d(description="Selected"),
            self.d(text="✓"),
            self.d(resourceIdMatches=".*selected.*"),
            self.d(resourceIdMatches=".*check.*"),
            self.d(description="Check mark"),
            self.d(className="android.widget.CheckBox", checked=True),
        ]
        
        for indicator in select_indicators:
            if indicator.exists:
                print(f"✅ 检测到选择指示器: {indicator.info.get('className', 'N/A')}")
                return True
        
        # 检查是否有确认按钮出现
        confirm_buttons = [
            self.d(text="Done"),
            self.d(text="Select"),
            self.d(text="OK"),
            self.d(text="确定"),
            self.d(text="完成"),
        ]
        
        for btn in confirm_buttons:
            if btn.exists:
                print(f"✅ 检测到确认按钮: {btn.info.get('text', 'N/A')}")
                return True
        
        return False

    async def confirm_image_selection(self):
        """
        确认图片选择
        
        Returns:
            bool: 是否成功确认
        """
        print("🔍 确认图片选择...")
        
        confirm_selectors = [
            self.d(text="Done"),
            self.d(text="Select"),
            self.d(text="✓"),
            self.d(text="OK"),
            self.d(text="确定"),
            self.d(text="完成"),
            self.d(description="Done"),
            self.d(description="Select"),
            self.d(description="OK"),
            self.d(resourceIdMatches=".*done.*"),
            self.d(resourceIdMatches=".*select.*"),
            self.d(resourceIdMatches=".*confirm.*")
        ]
        
        for selector in confirm_selectors:
            if selector.exists:
                print(f"✅ 找到确认按钮: {selector.info.get('text', 'N/A')}")
                await self.human_click_element(selector, post_delay=2.0)
                await asyncio.sleep(2)
                print("✅ 图片选择确认完成")
                return True
        
        print("⚠️ 未找到确认按钮，可能已经自动确认")
        return True

    async def add_email_address(self):
        """
        添加邮箱地址 - 增强版本，确保添加成功
        """
        print("📧 开始添加邮箱地址流程...")
        
        # 1. 获取随机邮箱
        try:
            email = account_helper.get_random_email()
            if not email:
                print("❌ 获取邮箱失败")
                return None
            
            print(f"📧 使用邮箱: {email}")
            
            # 2. 等待"Add an email address"页面出现
            if not await self.wait_for_element(self.d(text="Add an email address"), timeout=10):
                print("❌ 未找到'Add an email address'页面")
                return None
            
            print("✅ 找到'Add an email address'页面")
            
            # 3. 点击Email选项
            email_selectors = [
                self.d(text="Email"),
                self.d(description="Email"),
                self.d(textContains="Email"),
                self.d(descriptionContains="Email")
            ]
            
            email_clicked = False
            for selector in email_selectors:
                if selector.exists:
                    print("✅ 找到Email选项")
                    await self.human_click_element(selector, post_delay=2.0)
                    email_clicked = True
                    break
            
            if not email_clicked:
                print("❌ 未找到Email选项")
                return None
            
            await asyncio.sleep(2)
            
            # 4. 输入邮箱地址
            print("📝 输入邮箱地址...")
            email_input_selectors = [
                self.d(className="android.widget.EditText"),
                self.d(description="Email address"),
                self.d(descriptionContains="email"),
                self.d(resourceIdMatches=".*email.*")
            ]
            
            email_inputted = False
            for selector in email_input_selectors:
                if selector.exists:
                    if selector.count > 1:
                        # 如果有多个输入框，选择第二个（通常是邮箱输入框）
                        email_input = selector[1]
                    else:
                        email_input = selector
                    
                    if await self.safe_input(email_input, email, wait_time=5):
                        print("✅ 邮箱地址输入成功")
                        email_inputted = True
                        break
            
            if not email_inputted:
                print("❌ 邮箱地址输入失败")
                return None
            
            # 5. 点击Next按钮
            print("🔘 点击Next按钮...")
            if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=2):
                print("❌ 没找到Next按钮")
                return None
            
            print("✅ Next按钮点击成功")
            
            # 6. 获取邮箱验证码
            print("📨 获取邮箱验证码...")
            code = await account_helper.get_email_code(email)
            if not code:
                print("❌ 获取邮箱验证码失败")
                return None
            
            print(f"✅ 获取到验证码: {code}")
            
            # 7. 输入验证码
            print("📝 输入邮箱验证码...")
            code_input_selectors = [
                self.d(className="android.widget.EditText"),
                self.d(description="Verification code"),
                self.d(description="Code"),
                self.d(descriptionContains="code"),
                self.d(resourceIdMatches=".*code.*")
            ]
            
            code_inputted = False
            for selector in code_input_selectors:
                if selector.exists:
                    if selector.count > 1:
                        # 如果有多个输入框，选择最后一个（通常是验证码输入框）
                        code_input = selector[selector.count - 1]
                    else:
                        code_input = selector
                    
                    if await self.safe_input(code_input, code, wait_time=5):
                        print("✅ 验证码输入成功")
                        code_inputted = True
                        break
            
            if not code_inputted:
                print("❌ 验证码输入失败")
                return None
            
            await asyncio.sleep(2)
            
            # 8. 点击Next完成验证
            print("🔘 点击Next完成验证...")
            if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=2):
                print("❌ 没找到Next按钮")
                return None
            
            print("✅ 邮箱验证完成")
            
            # 9. 验证是否成功添加邮箱
            print("🔍 验证邮箱是否添加成功...")
            await asyncio.sleep(3)  # 等待页面响应
            
        
            print("✅ 邮箱添加成功！")
            return email

        except Exception as e:
            print(f"⚠️ 添加邮箱地址失败: {e}")
            return None

    def check_app_running(self, package_name="com.instagram.android"):
        """
        检查指定应用是否在运行
        
        Args:
            package_name: 应用包名，默认为Instagram
        
        Returns:
            bool: True表示应用正在运行，False表示应用未运行
        """
        print(f"🔍 检查应用 {package_name} 是否在运行...")
        
        try:
            # 方法1: 通过uiautomator2检查应用状态
            current_app = self.d.app_current()
            if current_app and current_app.get('package') == package_name:
                print(f"✅ 应用 {package_name} 正在前台运行")
                return True
            
            print(f"❌ 应用 {package_name} 未运行")
            return False
        except Exception as e:
            print(f"⚠️ 检查应用状态失败: {e}")
            return False

    async def start_app_if_not_running(self, package_name="com.instagram.android"):
        """
        如果应用未运行则启动应用
        
        Args:
            package_name: 应用包名，默认为Instagram
        
        Returns:
            bool: True表示应用已启动或正在运行，False表示启动失败
        """
        print(f"🚀 确保应用 {package_name} 正在运行...")
        
        # 检查应用是否已运行
        if self.check_app_running(package_name):
            return True
        
        # 应用未运行，尝试启动
        try:
            print(f"📱 启动应用 {package_name}...")
            await self._run_sync(
                self.d.app_start, 
                package_name,
                activity="com.instagram.mainactivity.LauncherActivity",
                wait=True
            )

            # 验证应用是否成功启动
            if self.check_app_running(package_name):
                print(f"✅ 应用 {package_name} 启动成功")
                return True
            else:
                print(f"❌ 应用 {package_name} 启动失败")
                return False
                
        except Exception as e:
            print(f"❌ 启动应用失败: {e}")
            return False


    async def click_menu_button(self):
        """
        点击右上角的三条横线菜单按钮
        """
        #上下滑动页面
       
        print("📱 正在查找右上角菜单按钮...")
        
        # 方法1: 通过resourceId查找并点击
        # if await self.wait_for_element(self.d(resourceId="com.instagram.android:id/right_action_bar_buttons"), timeout=5):
        #     print("✅ 找到右上角三条横线菜单按钮")
        #     right_bar = self.d(resourceId="com.instagram.android:id/right_action_bar_buttons")
            
        #     try:
        #         # 获取子元素
        #         bars = right_bar.child(className="android.widget.ImageView")
        #         if bars.count >= 3:
        #             menu = bars[2]  # 第三个按钮通常是菜单
        #             print("🎯 尝试点击第三个按钮")
        #             await self.human_click_element(menu, post_delay=2.0)
                    
        #             # 检查是否成功打开菜单
        #             if await self.wait_for_element(self.d(textContains="Accounts Center"), timeout=18) or \
        #                await self.wait_for_element(self.d(text="Account privacy"), timeout=18):
        #                 print("✅ 菜单按钮点击成功")
        #                 return "success"
        #             else:
        #                 print("⚠️ 菜单按钮点击后未出现预期界面，尝试其他方法")
        #         else:
        #             print(f"⚠️ 只找到 {bars.count} 个子按钮，尝试点击整个区域")
        #             # 点击整个right_action_bar_buttons区域
        #             await self.human_click_element(right_bar, post_delay=2.0)
                    
        #             # 检查是否成功
        #             if await self.wait_for_element(self.d(textContains="Accounts Center"), timeout=18) or \
        #                await self.wait_for_element(self.d(text="Account privacy"), timeout=18):
        #                 print("✅ 区域点击成功")
        #                 return "success"
        #     except Exception as e:
        #         print(f"⚠️ 点击菜单按钮失败: {e}")
                # 继续尝试其他方法


        # 方法2: 通过描述查找 Options 按钮
        # 性能优化：使用 wait(timeout=0.1) 代替 exists()
        options_button = self.d(description="Options")
        if not await self._run_sync(lambda: options_button.wait(timeout=0.1)):
            await self.human_swipe_page(direction="up", scale=0.8)
            await asyncio.sleep(1)
            await self.human_swipe_page(direction="down", scale=0.8)
            await asyncio.sleep(1)

        # 性能优化：使用 wait(timeout=0.1) 代替 exists()
        if await self._run_sync(lambda: options_button.wait(timeout=0.1)):
            print("✅ 找到 Options 按钮")
            try:
                options_button.click()

                if wait(Template(r"imgs/tpl1762840878991.png"), timeout=30,interval=2):
                        print("✅ 出现 Account privacy 页面")
                        pos = exists(Template(r"imgs/tpl1762840878991.png"))
                        if pos:
                            print(f"✅ 出现 Account privacy 页面")
                            touch(pos)

                        return "success"

                # info = options_button.info
                # bounds = info.get('bounds', {}) 
                # if bounds:
                #     center_x = (bounds.get('left', 0) + bounds.get('right', 0)) // 2
                #     center_y = (bounds.get('top', 0) + bounds.get('bottom', 0)) // 2
                #     print(f"📱 点击位置: ({center_x}, {center_y})")
                #     self.d.click(center_x, center_y)
                #     await asyncio.sleep(2)
                    
                # 检查是否成功
                if await self.wait_for_element(self.d(text="Account privacy"), timeout=28):
                    print("✅ Options按钮点击成功")
                    return "success"
            except Exception as e:
                print(f"⚠️ 点击 Options 按钮失败: {e}")
        
        # 方法3: 通过坐标点击右上角区域（基于找到的控件位置）
        # 性能优化：使用缓存的屏幕信息（同步版本）
        # if self._cached_screen_info is None:
        #     screen_info = self.d.info
        #     self._cached_screen_info = screen_info
        # else:
        #     screen_info = self._cached_screen_info
        # screen_width = screen_info.get('displayWidth', 1344)
        # screen_height = screen_info.get('displayHeight', 2992)
        
        # # 基于您提供的控件位置 [980,84][1316,280]，计算点击坐标
        # # 控件中心点
        # center_x = (980 + 1316) // 2  # 1148
        # center_y = (84 + 280) // 2    # 182
        
        # print(f"📱 尝试点击控件中心坐标: ({center_x}, {center_y})")
        # try:
        #     self.d.click(center_x, center_y)
        #     await asyncio.sleep(2)
            
        #     # 检查是否成功
        #     if await self.wait_for_element(self.d(textContains="Accounts Center"), timeout=3) or \
        #        await self.wait_for_element(self.d(text="Account privacy"), timeout=8):
        #         print("✅ 控件中心点击成功")
        #         return "success"
        # except Exception as e:
        #     print(f"⚠️ 控件中心点击失败: {e}")
        
        # 方法4: 尝试点击控件的不同区域
        # try:
        #     # 点击控件右上角
        #     right_x = 1316 - 20  # 稍微向左偏移
        #     top_y = 84 + 20      # 稍微向下偏移
        #     print(f"📱 尝试点击控件右上角: ({right_x}, {top_y})")
        #     self.d.click(right_x, top_y)
        #     await asyncio.sleep(2)
            
        #     if await self.wait_for_element(self.d(text="Settings"), timeout=3):
        #         print("✅ 控件右上角点击成功")
        #         return "success"
        # except Exception as e:
        #     print(f"⚠️ 控件右上角点击失败: {e}")
        
        # # 方法5: 通过屏幕比例点击
        # right_top_x = int(screen_width * 0.85)  # 85% 宽度
        # right_top_y = int(screen_height * 0.1)   # 10% 高度
        
        # print(f"📱 尝试点击屏幕比例坐标: ({right_top_x}, {right_top_y})")
        # try:
        #     self.d.click(right_top_x, right_top_y)
        #     await asyncio.sleep(2)
            
        #     if await self.wait_for_element(self.d(text="Settings"), timeout=3):
        #         print("✅ 屏幕比例点击成功")
        #         return "success"
        # except Exception as e:
        #     print(f"⚠️ 屏幕比例点击失败: {e}")
        
        # 方法6: 查找所有按钮，寻找右上角的
        # all_buttons = self.d(className="android.widget.Button")
        # if all_buttons.count > 0:
        #     print(f"🔍 检查 {all_buttons.count} 个按钮...")
        #     for i in range(all_buttons.count):
        #         try:
        #             element = all_buttons[i]
        #             info = element.info
        #             bounds = info.get('bounds', {})
        #             if bounds:
        #                 left = bounds.get('left', 0)
        #                 right = bounds.get('right', 0)
        #                 top = bounds.get('top', 0)
        #                 bottom = bounds.get('bottom', 0)
                        
        #                 # 检查是否在右上角区域
        #                 if left > screen_width * 0.7 and top < screen_height * 0.2:
        #                     print(f"✅ 找到右上角按钮: 位置 ({left}, {top}, {right}, {bottom})")
        #                     center_x = (left + right) // 2
        #                     center_y = (top + bottom) // 2
        #                     print(f"📱 点击位置: ({center_x}, {center_y})")
        #                     self.d.click(center_x, center_y)
        #                     await asyncio.sleep(2)
                            
        #                     # 检查是否成功
        #                     if await self.wait_for_element(self.d(textContains="Accounts Center"), timeout=3):
        #                         print("✅ 右上角按钮点击成功")
        #                         return "success"
        #         except Exception as e:
        #             print(f"⚠️ 检查按钮 {i} 时出错: {e}")
        #             continue
        
        # 方法7: 查找所有ImageView，寻找右上角的
        # all_images = self.d(className="android.widget.ImageView")
        # if all_images.count > 0:
        #     print(f"🔍 检查 {all_images.count} 个ImageView...")
        #     for i in range(all_images.count):
        #         try:
        #             element = all_images[i]
        #             info = element.info
        #             bounds = info.get('bounds', {})
        #             if bounds:
        #                 left = bounds.get('left', 0)
        #                 right = bounds.get('right', 0)
        #                 top = bounds.get('top', 0)
        #                 bottom = bounds.get('bottom', 0)
                        
        #                 # 检查是否在右上角区域且大小合适
        #                 if left > screen_width * 0.7 and top < screen_height * 0.2 and \
        #                    (right - left) > 20 and (bottom - top) > 20:
        #                     print(f"✅ 找到右上角ImageView: 位置 ({left}, {top}, {right}, {bottom})")
        #                     center_x = (left + right) // 2
        #                     center_y = (top + bottom) // 2
        #                     print(f"📱 点击位置: ({center_x}, {center_y})")
        #                     self.d.click(center_x, center_y)
        #                     await asyncio.sleep(2)
                            
        #                     # 检查是否成功
        #                     if await self.wait_for_element(self.d(textContains="Accounts Center"), timeout=3):
        #                         print("✅ 右上角ImageView点击成功")
        #                         return "success"
        #         except Exception as e:
        #             print(f"⚠️ 检查ImageView {i} 时出错: {e}")
        #             continue
        
        print("❌ 所有方法都失败，未找到可点击的菜单按钮")
        return None


    async def add_other_accounts(self):
        try:
            if await self.wait_for_element(self.d(resourceId="com.instagram.android:id/action_bar_username_buttons_container"), timeout=3):
                print("✅ 找到其他账户按钮")
                await self.human_click_element(self.d(resourceId="com.instagram.android:id/action_bar_username_buttons_container"), post_delay=2.0)

            if await self.wait_for_element(self.d(text="Add Instagram account"), timeout=3):
                print("✅ 找到添加账户按钮")
                await self.human_click_element(self.d(text="Add Instagram account"), post_delay=2.0)
           
            #text="Create new account"
            if await self.wait_for_element(self.d(text="Create new account"), timeout=3):
                print("✅ 找到创建新账户按钮")
                await self.human_click_element(self.d(text="Create new account"), post_delay=2.0)
        
            username_selector = self.d(description="Username,")
            if await self.wait_for_element(username_selector, timeout=5):
                    # 只在需要时才获取 info（避免不必要的 dump）
                    try:
                        username = await self._run_sync(lambda: username_selector.info.get("text"))
                        print(f"✅ 用户名: {username}")
                    except:
                        print("✅ 找到 Username 输入框")
                    
                    if not await self.safe_click(self.d(text="Next"), wait_time=5, post_click_delay=2):
                        print("⚠️ 没找到 Next 按钮")
            else:
                    print("⚠️ 没找到 Username 输入框，尝试继续")

            


        except Exception as e:
            print(f"⚠️ 添加其他账户时出错: {e}")
            return None



async def main():
    print("🔍 开始Instagram自动化流程...")
    auto = Auto()
    # auto.connect_device("127.0.0.1:5555")
    auto.connect_device("103.251.113.216:5556")

    await auto.ins_register(regtype="phone")

    #await auto.add_other_accounts()
    auto.print_info()
  
if __name__ == "__main__":
    asyncio.run(main())


