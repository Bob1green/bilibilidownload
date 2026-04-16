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
    """获取视频下载地址 - 同时获取视频和音频"""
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
        
        # 获取视频播放地址 - 使用 dash 格式
        play_url = f'https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn=80&fnver=0&fnval=4048&fourk=1'
        
        response = requests.get(play_url, headers=headers, timeout=10)
        play_data = response.json()
        
        if play_data.get('code') == 0:
            data = play_data['data']
            
            # 使用 dash 格式（视频和音频分开）
            if 'dash' in data and data['dash']:
                dash = data['dash']
                
                # 获取视频流
                video_url = None
                video_size = 0
                if 'video' in dash and len(dash['video']) > 0:
                    video = dash['video'][0]
                    video_url = video.get('baseUrl') or video.get('url')
                    video_size = video.get('size', 0)
                
                # 获取音频流
                audio_url = None
                audio_size = 0
                if 'audio' in dash and len(dash['audio']) > 0:
                    audio = dash['audio'][0]
                    audio_url = audio.get('baseUrl') or audio.get('url')
                    audio_size = audio.get('size', 0)
                
                if video_url and audio_url:
                    return {
                        'video_url': video_url,
                        'audio_url': audio_url,
                        'video_size': video_size,
                        'audio_size': audio_size,
                        'total_size': video_size + audio_size,
                        'quality': dash['video'][0].get('id', 80)
                    }
            
            # 使用 durl 格式（备用，音视频合并的）
            if 'durl' in data and data['durl']:
                durl = data['durl']
                if len(durl) > 0:
                    return {
                        'video_url': durl[0].get('url'),
                        'audio_url': None,
                        'video_size': durl[0].get('size', 0),
                        'audio_size': 0,
                        'total_size': durl[0].get('size', 0),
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
    """后端直接下载视频到本地download文件夹，使用FFmpeg合并音视频"""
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
        file_size_mb = round(video_info['total_size'] / (1024 * 1024), 2) if video_info['total_size'] else 0
        
        # 使用正确的headers下载
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.bilibili.com',
            'Accept': '*/*',
            'Accept-Encoding': 'identity',
            'Connection': 'keep-alive'
        }
        
        # 下载视频流
        print(f"正在下载视频流...")
        video_path = os.path.join(DOWNLOAD_DIR, f"temp_video_{bvid}.mp4")
        response = requests.get(video_info['video_url'], headers=headers, stream=True, timeout=120)
        response.raise_for_status()
        
        with open(video_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        
        print(f"视频流下载完成: {os.path.getsize(video_path)} bytes")
        
        # 如果有音频流，下载音频流并合并
        if video_info.get('audio_url'):
            print(f"正在下载音频流...")
            audio_path = os.path.join(DOWNLOAD_DIR, f"temp_audio_{bvid}.m4a")
            response = requests.get(video_info['audio_url'], headers=headers, stream=True, timeout=120)
            response.raise_for_status()
            
            with open(audio_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            print(f"音频流下载完成: {os.path.getsize(audio_path)} bytes")
            
            # 使用FFmpeg合并视频和音频
            if FFMPEG_PATH:
                print(f"正在使用FFmpeg合并视频和音频...")
                import subprocess
                
                ffmpeg_cmd = [
                    FFMPEG_PATH,
                    '-i', video_path,
                    '-i', audio_path,
                    '-c:v', 'copy',
                    '-c:a', 'copy',
                    '-y',
                    filepath
                ]
                
                print(f"执行命令: {' '.join(ffmpeg_cmd)}")
                result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, timeout=300)
                
                if result.returncode == 0:
                    print(f"FFmpeg合并成功!")
                    # 合并成功，删除临时文件
                    if os.path.exists(video_path):
                        os.remove(video_path)
                    if os.path.exists(audio_path):
                        os.remove(audio_path)
                else:
                    print(f"FFmpeg error: {result.stderr}")
                    # 如果ffmpeg失败，至少保留视频文件
                    if os.path.exists(video_path):
                        os.rename(video_path, filepath)
                    if os.path.exists(audio_path):
                        os.remove(audio_path)
            else:
                print("警告: 未找到FFmpeg，只保存视频流（无声音）")
                if os.path.exists(video_path):
                    os.rename(video_path, filepath)
                if os.path.exists(audio_path):
                    os.remove(audio_path)
        else:
            # 没有音频流（durl格式已包含音频），直接使用视频文件
            print(f"使用durl格式（已包含音频）")
            if os.path.exists(video_path):
                os.rename(video_path, filepath)
        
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
        import traceback
        print(f"下载错误: {traceback.format_exc()}")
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
