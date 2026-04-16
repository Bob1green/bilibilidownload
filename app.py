from flask import Flask, render_template, request, jsonify, Response
from flask_cors import CORS
import requests
import re
import os
import json
from datetime import datetime

app = Flask(__name__)
CORS(app)

DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'download')
HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'download_history.json')

# 确保下载目录存在
if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)

# 查找FFmpeg路径
def find_ffmpeg():
    """查找FFmpeg可执行文件"""
    # 常见路径
    common_paths = [
        'ffmpeg',  # PATH中的ffmpeg
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ffmpeg', 'bin', 'ffmpeg.exe'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ffmpeg.exe'),
        r'C:\ffmpeg\bin\ffmpeg.exe',
        r'C:\Program Files\ffmpeg\bin\ffmpeg.exe',
    ]
    
    for path in common_paths:
        if os.path.exists(path) or path == 'ffmpeg':
            return path
    
    return None

FFMPEG_PATH = find_ffmpeg()

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

def save_history(history):
    with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

def extract_bvid(url):
    patterns = [
        r'BV([a-zA-Z0-9]+)',
        r'bilibili\.com/video/BV([a-zA-Z0-9]+)',
        r'bilibili\.com/video/av(\d+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(0) if 'BV' in match.group(0) else f"av{match.group(1)}"
    return None

def get_video_info(bvid):
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.bilibili.com'
        }
        
        if bvid.startswith('BV'):
            api_url = f'https://api.bilibili.com/x/web-interface/view?bvid={bvid}'
        else:
            aid = bvid.replace('av', '')
            api_url = f'https://api.bilibili.com/x/web-interface/view?aid={aid}'
        
        response = requests.get(api_url, headers=headers, timeout=10)
        data = response.json()
        
        if data.get('code') == 0:
            video_data = data['data']
            return {
                'success': True,
                'bvid': video_data.get('bvid', ''),
                'aid': video_data.get('aid', ''),
                'title': video_data.get('title', ''),
                'description': video_data.get('desc', ''),
                'pic': video_data.get('pic', ''),
                'pubdate': datetime.fromtimestamp(video_data.get('pubdate', 0)).strftime('%Y-%m-%d'),
                'owner': video_data.get('owner', {}).get('name', ''),
                'duration': video_data.get('duration', 0),
                'stat': {
                    'view': video_data.get('stat', {}).get('view', 0),
                    'like': video_data.get('stat', {}).get('like', 0),
                    'coin': video_data.get('stat', {}).get('coin', 0),
                }
            }
        else:
            return {'success': False, 'error': data.get('message', '未知错误')}
    except Exception as e:
        return {'success': False, 'error': str(e)}

def get_video_download_info(bvid):
    """获取视频下载地址"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.bilibili.com'
        }
        
        # 获取视频信息
        info_url = f'https://api.bilibili.com/x/web-interface/view?bvid={bvid}'
        response = requests.get(info_url, headers=headers, timeout=10)
        data = response.json()
        
        if data.get('code') != 0:
            return None
        
        video_data = data['data']
        cid = video_data['cid']
        
        # 获取视频播放地址 - 尝试多种方式
        # 方式1: 使用 dash 格式（支持高清）
        play_url = f'https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn=80&fnver=0&fnval=4048&fourk=1'
        
        response = requests.get(play_url, headers=headers, timeout=10)
        play_data = response.json()
        
        if play_data.get('code') == 0:
            data = play_data['data']
            
            # 优先使用 dash 格式
            if 'dash' in data and data['dash']:
                dash = data['dash']
                if 'video' in dash and len(dash['video']) > 0:
                    # 选择第一个视频流（通常是最高质量）
                    video = dash['video'][0]
                    video_url = video.get('baseUrl') or video.get('url')
                    if video_url:
                        return {
                            'url': video_url,
                            'size': video.get('size', 0),
                            'quality': video.get('id', 80)
                        }
            
            # 使用 durl 格式（备用）
            if 'durl' in data and data['durl']:
                durl = data['durl']
                if len(durl) > 0:
                    return {
                        'url': durl[0].get('url'),
                        'size': durl[0].get('size', 0),
                        'quality': 80
                    }
        
        # 方式2: 尝试不同的 fnval 参数
        for fnval in [16, 0]:
            play_url = f'https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn=80&fnver=0&fnval={fnval}&fourk=1'
            response = requests.get(play_url, headers=headers, timeout=10)
            play_data = response.json()
            
            if play_data.get('code') == 0:
                data = play_data['data']
                if 'durl' in data and data['durl']:
                    durl = data['durl']
                    if len(durl) > 0:
                        return {
                            'url': durl[0].get('url'),
                            'size': durl[0].get('size', 0),
                            'quality': 80
                        }
        
        return None
    except Exception as e:
        print(f"Get video URL error: {e}")
        return None

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/parse', methods=['POST'])
def parse_video():
    data = request.get_json()
    url = data.get('url', '')
    
    if not url:
        return jsonify({'success': False, 'error': '请输入视频URL'})
    
    bvid = extract_bvid(url)
    if not bvid:
        return jsonify({'success': False, 'error': '无法识别B站视频链接，请检查URL格式'})
    
    video_info = get_video_info(bvid)
    return jsonify(video_info)

@app.route('/api/download', methods=['POST'])
def download_video():
    """后端直接下载视频到本地download文件夹"""
    data = request.get_json()
    bvid = data.get('bvid', '')
    title = data.get('title', 'unknown')
    
    if not bvid:
        return jsonify({'success': False, 'error': '缺少视频ID'})
    
    try:
        # 获取视频下载信息
        video_info = get_video_download_info(bvid)
        
        if not video_info:
            return jsonify({
                'success': False, 
                'error': '无法获取视频下载地址。可能原因：\n1. 该视频需要登录才能下载\n2. 该视频受版权保护\n3. 该视频设置了下载限制\n\n建议：尝试下载其他视频'
            })
        
        # 创建安全的文件名
        safe_title = re.sub(r'[\\/*?:"<>|]', "_", title)[:50]
        filename = f"{safe_title}_{bvid}.mp4"
        filepath = os.path.join(DOWNLOAD_DIR, filename)
        
        # 计算文件大小
        file_size_mb = round(video_info['size'] / (1024 * 1024), 2) if video_info['size'] else 0
        
        # 使用正确的headers下载视频
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.bilibili.com',
            'Accept': '*/*',
            'Accept-Encoding': 'identity',
            'Connection': 'keep-alive'
        }
        
        # 下载视频到本地
        response = requests.get(video_info['url'], headers=headers, stream=True, timeout=120)
        response.raise_for_status()
        
        total_size = int(response.headers.get('content-length', 0)) or video_info.get('size', 0)
        downloaded = 0
        
        with open(filepath, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
        
        # 记录到历史
        history = load_history()
        history.append({
            'title': title,
            'bvid': bvid,
            'filename': filename,
            'file_size': f"{file_size_mb} MB" if file_size_mb > 0 else '未知',
            'download_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'status': '下载成功'
        })
        save_history(history)
        
        # 返回下载信息
        return jsonify({
            'success': True,
            'filename': filename,
            'file_size': file_size_mb,
            'filepath': filepath
        })
            
    except Exception as e:
        return jsonify({'success': False, 'error': f'下载失败: {str(e)}'})

@app.route('/api/proxy_download', methods=['POST'])
def proxy_download():
    """代理下载视频 - 解决跨域和403问题"""
    data = request.get_json()
    video_url = data.get('video_url', '')
    filename = data.get('filename', 'video.mp4')
    file_size = data.get('file_size', 0)
    
    if not video_url:
        return jsonify({'success': False, 'error': '缺少视频URL'})
    
    try:
        # 使用正确的headers下载视频
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.bilibili.com',
            'Accept': '*/*',
            'Accept-Encoding': 'identity',
            'Connection': 'keep-alive'
        }
        
        # 流式下载视频
        def generate():
            try:
                response = requests.get(video_url, headers=headers, stream=True, timeout=60)
                response.raise_for_status()
                
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        yield chunk
            except Exception as e:
                print(f"Stream download error: {e}")
                yield b''
        
        return Response(
            generate(),
            mimetype='video/mp4',
            headers={
                'Content-Disposition': f'attachment; filename="{filename}"',
                'Content-Type': 'video/mp4',
                'Content-Length': str(file_size)
            }
        )
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'下载失败: {str(e)}'})

@app.route('/api/proxy_image')
def proxy_image():
    """代理加载B站图片，解决跨域问题"""
    image_url = request.args.get('url', '')
    
    if not image_url:
        return jsonify({'success': False, 'error': '缺少图片URL'})
    
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.bilibili.com'
        }
        
        response = requests.get(image_url, headers=headers, timeout=10)
        response.raise_for_status()
        
        # 获取图片类型
        content_type = response.headers.get('Content-Type', 'image/jpeg')
        
        return Response(
            response.content,
            mimetype=content_type,
            headers={
                'Cache-Control': 'public, max-age=3600'
            }
        )
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'加载图片失败: {str(e)}'})

@app.route('/api/history', methods=['GET'])
def get_history():
    history = load_history()
    return jsonify({'success': True, 'history': history})

@app.route('/api/clear_history', methods=['POST'])
def clear_history():
    save_history([])
    return jsonify({'success': True, 'message': '历史记录已清空'})

if __name__ == '__main__':
    print('=' * 50)
    print('映杰bilibili视频下载器')
    print('=' * 50)
    print('正在启动服务器...')
    print('请在浏览器中访问: http://127.0.0.1:5000/')
    print('=' * 50)
    app.run(debug=True, host='0.0.0.0', port=5000)
