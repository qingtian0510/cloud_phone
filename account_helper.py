#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
账户信息获取辅助模块
功能：
1. 获取随机用户信息（人物信息）
2. 获取邮箱
3. 获取电话
4. 获取验证码（邮箱、电话、Google验证器）
5. 下载和管理头像
"""

import os
import time
import random
import hmac
import base64
import struct
import hashlib
import requests
import asyncio
import re
from datetime import datetime


def get_google_auth_code(secret_key):
    """
    计算 Google 验证器的 TOTP 验证码
    
    Args:
        secret_key: Base32 编码的密钥字符串（如："HEFS AUNB SIHF UQFC MESO AFIO VGD4 G4CF"）
    
    Returns:
        str: 6位数字验证码
    """
    print(f"🔐 计算 Google 验证码...")
    
    try:
        # 1. 清理密钥：移除空格和特殊字符
        secret_key = secret_key.replace(' ', '').replace('-', '').upper()
        print(f"📍 清理后的密钥: {secret_key}")
        
        # 2. Base32 解码密钥
        try:
            key = base64.b32decode(secret_key, casefold=True)
        except Exception as e:
            print(f"❌ Base32 解码失败: {e}")
            return None
        
        # 3. 获取当前时间戳（30秒为一个周期）
        timestamp = int(time.time())
        time_counter = timestamp // 30
        print(f"⏰ 当前时间戳: {timestamp}, 时间计数器: {time_counter}")
        
        # 4. 将时间计数器转换为8字节的大端序字节串
        time_bytes = struct.pack('>Q', time_counter)
        
        # 5. 使用 HMAC-SHA1 计算哈希值
        hmac_hash = hmac.new(key, time_bytes, hashlib.sha1).digest()
        
        # 6. 动态截断（Dynamic Truncation）
        # 取哈希值最后一个字节的低4位作为偏移量
        offset = hmac_hash[-1] & 0x0F
        
        # 7. 从偏移量位置取4个字节
        truncated_hash = hmac_hash[offset:offset + 4]
        
        # 8. 将4字节转换为整数，并去掉最高位
        code_int = struct.unpack('>I', truncated_hash)[0] & 0x7FFFFFFF
        
        # 9. 对 1000000 取模，得到6位数字
        code = code_int % 1000000
        
        # 10. 格式化为6位字符串（不足6位前面补0）
        code_str = str(code).zfill(6)
        
        print(f"✅ 验证码计算成功: {code_str}")
        print(f"⏱️  剩余有效时间: {30 - (timestamp % 30)} 秒")
        
        return code_str
        
    except Exception as e:
        print(f"❌ 计算验证码时发生错误: {e}")
        import traceback
        traceback.print_exc()
        return None


def get_faker_user_info(quantity=1, api_url="https://fakerapi.it/api/v1/users", timeout=10):
    """
    从 FakerAPI 获取随机用户信息
    
    Args:
        quantity: 获取用户数量，默认为1
        api_url: API 地址
        timeout: 超时时间（秒）
    
    返回示例:
        {
            "status": "OK",
            "code": 200,
            "locale": "en_US",
            "seed": null,
            "total": 1,
            "data": [
                {
                    "id": 1,
                    "uuid": "932ac728-9f81-3d3a-abf7-a4fe7d86de58",
                    "firstname": "Felton",
                    "lastname": "Boyle",
                    "username": "efeest",
                    "password": "%k1SH$*f%QC=&p~MIaZ",
                    "email": "ivah.daugherty@runolfsdottir.org",
                    "ip": "114.167.243.197",
                    "macAddress": "CA:8E:CD:3D:D7:83",
                    "website": "http://fay.org",
                    "image": "http://placeimg.com/640/480/people"
                }
            ]
        }
    
    Returns:
        dict: 用户信息字典，失败返回 None
    """
    print(f"🔍 正在从 FakerAPI 获取随机用户信息（数量: {quantity}）...")
    
    try:
        # 构建请求 URL
        params = {"_quantity": quantity}
        resp = requests.get(api_url, params=params, timeout=timeout)
        resp.raise_for_status()
        
        # 解析 JSON
        data = resp.json()
        
        # 检查返回状态
        if data.get("status") == "OK" and data.get("data"):
            user_data = data["data"][0]  # 获取第一个用户
            
            # 提取关键信息并标准化格式
            user_info = {
                "name": {
                    "first": user_data.get("firstname", ""),
                    "last": user_data.get("lastname", ""),
                    "title": "Mr" if user_data.get("firstname") else "Ms"
                },
                "gender": "male",  # FakerAPI 没有性别字段，默认设为 male
                "email": user_data.get("email", ""),
                "phone": user_data.get("phone", ""),
                "username": user_data.get("username", ""),
                "picture": {
                    "large": user_data.get("image", ""),
                    "medium": user_data.get("image", ""),
                    "thumbnail": user_data.get("image", "")
                },
                "location": {
                    "street": {"number": "", "name": ""},
                    "city": "",
                    "state": "",
                    "country": "United States",
                    "postcode": ""
                },
                "dob": {
                    "date": "",
                    "age": random.randint(18, 65)
                },
                "login": {
                    "username": user_data.get("username", ""),
                    "password": user_data.get("password", "")
                },
                "faker_data": user_data  # 保留原始数据
            }
            
            full_name = f"{user_info['name']['first']} {user_info['name']['last']}".strip()
            
            print(f"✅ 获取用户信息成功:")
            print(f"   姓名: {full_name}")
            print(f"   用户名: {user_info['username']}")
            print(f"   邮箱: {user_info['email']}")
            print(f"   年龄: {user_info['dob']['age']}")
            print(f"   头像: {user_info['picture']['large']}")
            
            return user_info
        else:
            print("❌ API 返回数据格式错误")
            return None
            
    except requests.exceptions.Timeout:
        print(f"⚠️ 请求超时（{timeout}秒）")
        return None
    except requests.exceptions.RequestException as e:
        print(f"⚠️ 请求失败: {e}")
        return None
    except Exception as e:
        print(f"❌ 获取用户信息时发生错误: {e}")
        return None


def push_avatar_to_device(device, local_path, device_path="/sdcard/DCIM/Instagram/"):
    """
    将头像推送到设备相册
    
    Args:
        device: u2设备对象
        local_path: 本地文件路径
        device_path: 设备目标路径（默认是相册路径）
    
    Returns:
        string: 成功返回 "success"，失败返回 "failed"
    """
    print(f"📤 正在推送头像到设备...")
    
    try:
        # 确保设备目录存在
        device.shell(f"mkdir -p {device_path}")
        
        # 推送文件
        filename = os.path.basename(local_path)
        device_file_path = os.path.join(device_path, filename)
        
        device.push(local_path, device_file_path)
        
        # 刷新媒体库，让图片在相册中可见
        device.shell(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{device_file_path}")
        
        print(f"✅ 头像已推送到设备")
        print(f"   设备路径: {device_file_path}")
        
        return "success"
        
    except Exception as e:
        print(f"❌ 推送头像到设备时发生错误: {e}")
        return "failed"


def get_random_local_avatar(save_dir="avatars"):
    """
    从本地头像文件夹随机选择一个头像
    
    Args:
        save_dir: 头像文件夹路径
    
    Returns:
        str: 成功返回文件路径，失败返回 None
    """
    print(f"🎲 从本地头像文件夹随机选择头像...")
    
    try:
        if not os.path.exists(save_dir):
            print(f"❌ 头像文件夹不存在: {save_dir}")
            return None
        
        # 获取所有图片文件
        image_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp']
        image_files = []
        
        for file in os.listdir(save_dir):
            file_path = os.path.join(save_dir, file)
            if os.path.isfile(file_path):
                _, ext = os.path.splitext(file.lower())
                if ext in image_extensions:
                    image_files.append(file_path)
        
        if not image_files:
            print(f"❌ 文件夹中没有找到图片文件: {save_dir}")
            return None
        
        # 随机选择一个文件
        selected_file = random.choice(image_files)
        print(f"✅ 从本地随机选择头像成功!")
        print(f"   文件路径: {selected_file}")
        print(f"   文件大小: {os.path.getsize(selected_file)} 字节")
        
        return selected_file
        
    except Exception as e:
        print(f"❌ 从本地选择头像时发生错误: {e}")
        return None


def download_ai_avatar(save_dir="avatars", filename_prefix="ai_avatar", max_retries=3):
    """
    从 This Person Does Not Exist 网站下载AI生成的人脸头像
    如果多次下载失败，则从本地头像文件夹随机选择一个
    
    Args:
        save_dir: 保存目录
        filename_prefix: 文件名前缀
        max_retries: 最大重试次数
    
    Returns:
        str: 下载成功返回文件路径，失败返回 None
    """
    print("🤖 正在从 This Person Does Not Exist 下载AI头像...")
    
    # 尝试下载多次
    for attempt in range(1, max_retries + 1):
        try:
            print(f"📥 第 {attempt}/{max_retries} 次尝试下载...")
            
            # 创建保存目录
            if not os.path.exists(save_dir):
                os.makedirs(save_dir)
                print(f"📁 创建目录: {save_dir}")
            
            # 生成文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{filename_prefix}_{timestamp}.jpg"
            file_path = os.path.join(save_dir, filename)
            
            # 下载头像
            print(f"⬇️  正在下载AI生成头像...")
            response = requests.get("https://thispersondoesnotexist.com/", timeout=30)
            response.raise_for_status()
            
            # 保存文件
            with open(file_path, 'wb') as f:
                f.write(response.content)
            
            file_size = os.path.getsize(file_path)
            print(f"✅ AI头像下载成功!")
            print(f"   保存路径: {file_path}")
            print(f"   文件大小: {file_size} 字节")
            
            return file_path
            
        except requests.exceptions.Timeout:
            print(f"⚠️ 第 {attempt} 次下载超时")
            if attempt < max_retries:
                print("⏳ 等待3秒后重试...")
                time.sleep(3)
        except requests.exceptions.RequestException as e:
            print(f"⚠️ 第 {attempt} 次下载失败: {e}")
            if attempt < max_retries:
                print("⏳ 等待3秒后重试...")
                time.sleep(3)
        except Exception as e:
            print(f"❌ 第 {attempt} 次下载异常: {e}")
            if attempt < max_retries:
                print("⏳ 等待3秒后重试...")
                time.sleep(3)
    
    # 如果所有下载尝试都失败，从本地随机选择
    print(f"❌ 下载AI头像失败（已重试{max_retries}次），尝试从本地头像文件夹随机选择...")
    return get_random_local_avatar(save_dir)


def download_faker_avatar(user_info, save_dir="avatars", size="large"):
    """
    下载 FakerAPI 用户头像到本地
    
    Args:
        user_info: 用户信息字典（从 get_faker_user_info 获取）
        save_dir: 保存目录
        size: 头像尺寸，可选 "large"、"medium"、"thumbnail"
    
    Returns:
        str: 下载成功返回文件路径，失败返回 None
    """
    print(f"📷 正在下载 FakerAPI 用户头像（尺寸: {size}）...")
    
    try:
        # 获取头像 URL
        picture = user_info.get("picture", {})
        avatar_url = picture.get(size)
        
        if not avatar_url:
            print(f"❌ 未找到 {size} 尺寸的头像 URL")
            return None
        
        print(f"🔗 头像 URL: {avatar_url}")
        
        # 创建保存目录
        if not os.path.exists(save_dir):
            os.makedirs(save_dir)
            print(f"📁 创建目录: {save_dir}")
        
        # 生成文件名
        name = user_info.get("name", {})
        first_name = name.get("first", "unknown")
        last_name = name.get("last", "user")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # 从 URL 中提取文件扩展名
        file_extension = avatar_url.split('.')[-1].split('?')[0]
        if file_extension not in ['jpg', 'jpeg', 'png', 'gif']:
            file_extension = 'jpg'
        
        filename = f"faker_{first_name}_{last_name}_{timestamp}.{file_extension}"
        file_path = os.path.join(save_dir, filename)
        
        # 下载头像
        print(f"⬇️  正在下载...")
        response = requests.get(avatar_url, timeout=30)
        response.raise_for_status()
        
        # 保存文件
        with open(file_path, 'wb') as f:
            f.write(response.content)
        
        file_size = os.path.getsize(file_path)
        print(f"✅ FakerAPI 头像下载成功!")
        print(f"   保存路径: {file_path}")
        print(f"   文件大小: {file_size} 字节")
        
        return file_path
        
    except requests.exceptions.Timeout:
        print("⚠️ 下载超时")
        return None
    except requests.exceptions.RequestException as e:
        print(f"⚠️ 下载失败: {e}")
        return None
    except Exception as e:
        print(f"❌ 下载头像时发生错误: {e}")
        return None


def get_faker_user_with_avatar(quantity=1, download_avatar=True, push_to_device=False, device=None):
    """
    从 FakerAPI 获取随机用户信息并下载头像到设备相册
    
    Args:
        quantity: 获取用户数量，默认为1
        download_avatar: 是否下载头像到本地
        push_to_device: 是否推送头像到设备相册
        device: u2设备对象（如果push_to_device=True则必须提供）
    
    Returns:
        tuple: (user_info, avatar_path) 用户信息和头像路径
    """
    print("=" * 70)
    print(f"🎲 从 FakerAPI 获取随机用户信息（数量: {quantity}）")
    print("=" * 70)
    
    # 获取用户信息
    user_info = get_faker_user_info(quantity=quantity)
    
    if not user_info:
        print("❌ 获取用户信息失败")
        return None, None
    
    avatar_path = None
    
    # 下载头像
    if download_avatar and user_info.get("picture", {}).get("large"):
        print("📷 正在下载 FakerAPI 头像...")
        avatar_path = download_faker_avatar(user_info, save_dir="avatars")
        
        if avatar_path and push_to_device and device:
            # 推送到设备相册
            push_avatar_to_device(device, avatar_path)
    
    print("=" * 70)
    return user_info, avatar_path


def get_ai_avatar_with_user_info(download_avatar=True, push_to_device=False, device=None):
    """
    获取随机用户信息并下载AI生成的头像到设备相册
    
    Args:
        download_avatar: 是否下载头像到本地
        push_to_device: 是否推送头像到设备相册
        device: u2设备对象（如果push_to_device=True则必须提供）
    
    Returns:
        tuple: (user_info, avatar_path) 用户信息和头像路径
    """
    print("=" * 70)
    print(f"🎲 获取随机用户信息")
    print("=" * 70)
    
    # 获取用户信息
    user_info = get_faker_user_info()
    avatar_path = None
    
    # 下载AI生成的头像
    if download_avatar:
        avatar_path = download_ai_avatar(save_dir="avatars", filename_prefix="ai_avatar")
        
        if avatar_path and push_to_device and device:
            # 推送到设备相册
            push_avatar_to_device(device, avatar_path)
    
    print("=" * 70)
    return user_info, avatar_path


def get_random_phone(filename="phone_list.txt"):
    """
    从本地文件中获取随机手机号和URL
    
    Args:
        filename: 包含手机号和URL的文件名，格式为: 电话|URL
    
    Returns:
        tuple: (phone, phoneUrl) 手机号和验证码URL
    """
    print(f"📱 从文件 {filename} 读取手机号...")
    
    try:
        # 检查文件是否存在
        if not os.path.exists(filename):
            print(f"❌ 文件 {filename} 不存在")
            return "", ""
        
        # 读取文件内容
        with open(filename, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # 过滤空行和无效行
        valid_lines = []
        for line in lines:
            line = line.strip()
            if line and '|' in line:
                valid_lines.append(line)
        
        if not valid_lines:
            print(f"❌ 文件 {filename} 中没有有效数据")
            return "", ""
        
        # 随机选择一行
        selected_line = random.choice(valid_lines)
        parts = selected_line.split('|')
        
        if len(parts) >= 2:
            phone = parts[0].strip()
            phoneUrl = parts[1].strip()
            print(f"✅ 读取到手机号: {phone}")
            print(f"✅ 读取到URL: {phoneUrl}")
            return phone, phoneUrl
        else:
            print(f"❌ 数据格式错误: {selected_line}")
            return "", ""
            
    except Exception as e:
        print(f"❌ 读取手机号文件失败: {e}")
        return "", ""


async def get_phone_code(phoneUrl, timeout=10, max_retries=10, retry_interval=3):
    """
    获取手机号验证码
    
    Args:
        phoneUrl: 手机号验证码API地址
        timeout: 请求超时时间
        max_retries: 最大重试次数
        retry_interval: 重试间隔（秒）
    
    Returns:
        str: 验证码，失败返回 None
    """
    #print(f"📱 正在获取手机验证码: {phoneUrl}")
    
    for attempt in range(1, max_retries + 1):
        try:
            print(f"📱 第 {attempt} 次尝试获取验证码")
            resp = requests.get(phoneUrl, timeout=timeout)
            resp.raise_for_status()
            
            # 获取响应内容
            response_text = resp.text.strip()
            print(f"📱 API响应: {response_text}")
            
            # 解析验证码 - 支持多种格式
            code = None
            
            # 方法1: 查找 <#> 后面的数字（支持空格分隔）
            pattern1 = r'<#>\s*(\d{3}\s*\d{3})'
            match1 = re.search(pattern1, response_text)
            if match1:
                # 移除空格
                code = match1.group(1).replace(' ', '')
                print(f"✅ 通过模式1找到验证码: {code}")
            
            # 方法2: 查找 "is your Instagram code" 前面的数字（支持空格分隔）
            if not code:
                pattern2 = r'(\d{3}\s*\d{3})\s+is your Instagram code'
                match2 = re.search(pattern2, response_text)
                if match2:
                    # 移除空格
                    code = match2.group(1).replace(' ', '')
                    print(f"✅ 通过模式2找到验证码: {code}")
            
            # 方法3: 查找6位连续数字或空格分隔的6位数字
            if not code:
                # 先尝试查找连续6位数字
                pattern3a = r'\b(\d{6})\b'
                match3a = re.search(pattern3a, response_text)
                if match3a:
                    code = match3a.group(1)
                    print(f"✅ 通过模式3a找到验证码: {code}")
                else:
                    # 再尝试查找空格分隔的6位数字
                    pattern3b = r'\b(\d{3}\s+\d{3})\b'
                    match3b = re.search(pattern3b, response_text)
                    if match3b:
                        code = match3b.group(1).replace(' ', '')
                        print(f"✅ 通过模式3b找到验证码: {code}")
            
            # # 方法4: 查找 "code" 前后的数字
            # if not code:
            #     pattern4 = r'(\d{4,6})\s*code|code\s*(\d{4,6})'
            #     match4 = re.search(pattern4, response_text, re.IGNORECASE)
            #     if match4:
            #         code = match4.group(1) or match4.group(2)
            #         print(f"✅ 通过模式4找到验证码: {code}")
            
            # 方法5: 专门处理 <#> 508 794 格式
            if not code:
                pattern5 = r'<#>\s*(\d{3})\s+(\d{3})'
                match5 = re.search(pattern5, response_text)
                if match5:
                    code = match5.group(1) + match5.group(2)
                    print(f"✅ 通过模式5找到验证码: {code}")
            
            # 方法6: 查找任何4-6位数字
            if not code:
                pattern6 = r'\b(\d{4,6})\b'
                matches = re.findall(pattern6, response_text)
                if matches:
                    # 选择最可能的验证码（通常是6位数字）
                    for match in matches:
                        if len(match) == 6:
                            code = match
                            print(f"✅ 通过模式6找到验证码: {code}")
                            break
                    if not code and matches:
                        code = matches[0]  # 如果没有6位的，选择第一个
                        print(f"✅ 通过模式6找到验证码: {code}")
            
            if code:
                print(f"✅ 成功获取验证码: {code}")
                return code
            else:
                print(f"⚠️ 未找到验证码，响应内容: {response_text}")
                if attempt < max_retries:
                    print(f"⏳ 等待 {retry_interval} 秒后重试...")
                    await asyncio.sleep(retry_interval)
                    continue
                    
        except requests.exceptions.Timeout:
            print(f"⚠️ 请求超时（{timeout}秒）")
            if attempt < max_retries:
                print(f"⏳ 等待 {retry_interval} 秒后重试...")
                await asyncio.sleep(retry_interval)
                continue
        except requests.exceptions.RequestException as e:
            print(f"⚠️ 请求失败: {e}")
            if attempt < max_retries:
                print(f"⏳ 等待 {retry_interval} 秒后重试...")
                await asyncio.sleep(retry_interval)
                continue
        except Exception as e:
            print(f"❌ 获取验证码异常: {e}")
            if attempt < max_retries:
                print(f"⏳ 等待 {retry_interval} 秒后重试...")
                await asyncio.sleep(retry_interval)
                continue
    
    print(f"❌ 已达到最大重试次数 ({max_retries})，获取验证码失败")
    return None


def generate_random_password(length=12, include_uppercase=True, include_lowercase=True, include_digits=True, include_special=True):
    """
    生成随机密码
    
    Args:
        length: 密码长度，默认12位
        include_uppercase: 是否包含大写字母，默认True
        include_lowercase: 是否包含小写字母，默认True
        include_digits: 是否包含数字，默认True
        include_special: 是否包含特殊字符，默认True
    
    Returns:
        str: 生成的随机密码
    """
    import string
    
    print(f"🔐 正在生成随机密码（长度: {length}）...")
    
    # 定义字符集
    charset = ""
    
    if include_uppercase:
        charset += string.ascii_uppercase  # A-Z
    if include_lowercase:
        charset += string.ascii_lowercase  # a-z
    if include_digits:
        charset += string.digits  # 0-9
    if include_special:
        charset += "!@#$%^&*()_+-=[]{}|;:,.<>?"  # 特殊字符
    
    # 确保至少有一种字符类型
    if not charset:
        charset = string.ascii_letters + string.digits
    
    # 生成密码
    password = ''.join(random.choice(charset) for _ in range(length))
    
    print(f"✅ 密码生成成功: {password}")
    return password


def generate_random_name():
    """
    生成随机姓名
    
    Returns:
        str: 生成的随机姓名
    """
    # 常见的英文名字
    first_names = [
        "Alex", "Jordan", "Taylor", "Casey", "Morgan", "Riley", "Avery", "Quinn",
        "Blake", "Cameron", "Drew", "Emery", "Finley", "Hayden", "Jamie", "Kendall",
        "Logan", "Parker", "Reese", "Sage", "Skyler", "Tatum", "River", "Phoenix",
        "Rowan", "Sawyer", "Dakota", "Indigo", "Ocean", "Forest", "Meadow", "Willow",
        "Brooklyn", "Madison", "Addison", "Harper", "Aubrey", "Peyton", "Riley", "Quinn"
    ]
    
    # 常见的英文姓氏
    last_names = [
        "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
        "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez", "Wilson", "Anderson", "Thomas",
        "Taylor", "Moore", "Jackson", "Martin", "Lee", "Perez", "Thompson", "White",
        "Harris", "Sanchez", "Clark", "Ramirez", "Lewis", "Robinson", "Walker", "Young",
        "Allen", "King", "Wright", "Scott", "Torres", "Nguyen", "Hill", "Flores",
        "Green", "Adams", "Nelson", "Baker", "Hall", "Rivera", "Campbell", "Mitchell"
    ]
    
    # 随机选择名字和姓氏
    first_name = random.choice(first_names)
    last_name = random.choice(last_names)
    full_name = f"{first_name} {last_name}"
    
    print(f"🎲 生成随机姓名: {full_name}")
    return full_name
    

async def report_ins_register(phone, password, tfa_key, username,auth, api_url="https://localhost:3000/api/ins/register", timeout=30, max_retries=None, retry_interval=5):
    """
    上报 Instagram 注册信息到API，循环重试直到成功
    
    API 文档: POST https://localhost:3000/api/ins/register
    请求示例:
    {
        "phone": "+8613800138000",
        "password": "password123",
        "2fa": "ABCD1234",
        "username": "instagram_user"
    }
    
    Args:
        phone: 电话号码（如: "+8613800138000"）
        password: Instagram 密码
        tfa_key: 2FA 密钥（Google Authenticator 密钥）
        username: Instagram 用户名
        api_url: API地址，默认为 https://localhost:3000/api/ins/register
        timeout: 单次请求超时时间（秒），默认为 30
        max_retries: 最大重试次数，None 表示无限重试直到成功
        retry_interval: 重试间隔时间（秒），默认为 5
    
    Returns:
        bool: True表示上报成功（一定会成功，除非达到最大重试次数）
    """
    retry_count = 0
    
    while True:
        retry_count += 1
        print(f"📤 第 {retry_count} 次尝试上报 Instagram 注册信息: phone={phone}, username={username}")
        
        try:
            import json
            
            # 准备请求数据
            data = {
                "phone": str(phone),
                "password": str(password),
                "2fa": str(tfa_key),
                "username": str(username),
                "auth":str(auth)
            }
            
            # 设置请求头
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "Instagram-Auto-Register/1.0"
            }
            
            #print(f"📤 发送请求到: {api_url}")
            print(f"📤 请求数据: {json.dumps(data, ensure_ascii=False)}")
            
            # 发送POST请求
            response = requests.post(
                api_url,
                json=data,
                headers=headers,
                timeout=timeout
            )
            
            # 检查响应状态（201 表示创建成功）
            if response.status_code == 201:
                print("✅ Instagram 注册信息上报成功")
                try:
                    response_data = response.json()
                    print(f"📤 服务器响应: {response_data}")
                except:
                    print(f"📤 服务器响应: {response.text}")
                return True
            else:
                print(f"⚠️ 第 {retry_count} 次上报失败，状态码: {response.status_code}")
                print(f"📤 错误响应: {response.text}")
                if max_retries and retry_count >= max_retries:
                    print(f"❌ 已达到最大重试次数 ({max_retries})，停止重试")
                    return False
                print(f"⏳ 等待 {retry_interval} 秒后重试...")
                await asyncio.sleep(retry_interval)
                continue
                
        except requests.exceptions.Timeout:
            print(f"⚠️ 第 {retry_count} 次请求超时（{timeout}秒）")
            if max_retries and retry_count >= max_retries:
                print(f"❌ 已达到最大重试次数 ({max_retries})，停止重试")
                return False
            print(f"⏳ 等待 {retry_interval} 秒后重试...")
            await asyncio.sleep(retry_interval)
            continue
            
        except requests.exceptions.ConnectionError:
            print(f"⚠️ 第 {retry_count} 次连接失败")
            if max_retries and retry_count >= max_retries:
                print(f"❌ 已达到最大重试次数 ({max_retries})，停止重试")
                return False
            print(f"⏳ 等待 {retry_interval} 秒后重试...")
            await asyncio.sleep(retry_interval)
            continue
            
        except requests.exceptions.RequestException as e:
            print(f"⚠️ 第 {retry_count} 次请求异常: {e}")
            if max_retries and retry_count >= max_retries:
                print(f"❌ 已达到最大重试次数 ({max_retries})，停止重试")
                return False
            print(f"⏳ 等待 {retry_interval} 秒后重试...")
            await asyncio.sleep(retry_interval)
            continue
            
        except Exception as e:
            print(f"❌ 第 {retry_count} 次上报 Instagram 注册信息异常: {e}")
            import traceback
            traceback.print_exc()
            if max_retries and retry_count >= max_retries:
                print(f"❌ 已达到最大重试次数 ({max_retries})，停止重试")
                return False
            print(f"⏳ 等待 {retry_interval} 秒后重试...")
            await asyncio.sleep(retry_interval)
            continue
