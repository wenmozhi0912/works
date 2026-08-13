const http = require('http');
const https = require('https');
const fs = require('fs');
const path = require('path');

const ROOT = 'C:/Users/86176/AppData/Roaming/TRAE SOLO CN/ModularData/ai-agent/work-mode-projects/6a674d3b89d9e4c413ad413b/room-designer';
const ASSETS = path.join(ROOT, 'assets');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.png': 'image/png',
  '.json': 'application/json',
  '.svg': 'image/svg+xml'
};

// 下载远程图片到本地文件
function downloadImage(url, dest) {
  return new Promise((resolve, reject) => {
    const file = fs.createWriteStream(dest);
    const request = https.get(url, (response) => {
      if (response.statusCode === 200) {
        response.pipe(file);
        file.on('finish', () => {
          file.close(() => resolve(dest));
        });
      } else if (response.statusCode === 301 || response.statusCode === 302) {
        file.close();
        try { fs.unlinkSync(dest); } catch(e) {}
        downloadImage(response.headers.location, dest).then(resolve).catch(reject);
      } else {
        file.close();
        try { fs.unlinkSync(dest); } catch(e) {}
        reject(new Error('HTTP ' + response.statusCode));
      }
    });
    request.on('error', (err) => {
      file.close();
      try { fs.unlinkSync(dest); } catch(e) {}
      reject(err);
    });
    request.setTimeout(120000, () => {
      request.destroy();
      file.close();
      try { fs.unlinkSync(dest); } catch(e) {}
      reject(new Error('timeout'));
    });
  });
}

const server = http.createServer((req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return; }

  // AI 生图端点：调用 Pollinations API 下载图片到本地
  if (req.method === 'POST' && req.url === '/api/generate') {
    let body = '';
    req.on('data', c => body += c);
    req.on('end', async () => {
      let data;
      try { data = JSON.parse(body); } catch(e) { data = {}; }

      const prompt = data.prompt || 'cozy bedroom';
      const seed = Math.floor(Math.random() * 1000000);
      const encodedPrompt = encodeURIComponent(prompt);
      const imageUrl = 'https://image.pollinations.ai/prompt/' + encodedPrompt + '?width=1024&height=1024&nologo=true&seed=' + seed + '&model=flux';

      const filename = 'custom-' + Date.now() + '.jpg';
      const destPath = path.join(ASSETS, filename);

      console.log('[GENERATE] Seed:', seed, '| Prompt:', prompt.substring(0, 80));

      try {
        await downloadImage(imageUrl, destPath);
        const sizeKB = Math.round(fs.statSync(destPath).size / 1024);
        console.log('[GENERATE] Saved:', filename, '(' + sizeKB + 'KB)');
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({
          imageSrc: '../assets/' + filename,
          seed: seed
        }));
      } catch(err) {
        console.error('[GENERATE] Error:', err.message);
        try { fs.unlinkSync(destPath); } catch(e) {}
        res.writeHead(500, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: err.message }));
      }
    });
    return;
  }

  // 静态文件服务
  let urlPath = req.url.split('?')[0];
  if (urlPath === '/') urlPath = '/pages/index.html';
  const filePath = path.join(ROOT, urlPath);
  const ext = path.extname(filePath).toLowerCase();
  fs.readFile(filePath, (err, data) => {
    if (err) { res.writeHead(404); res.end('Not found: ' + urlPath); return; }
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
    res.end(data);
  });
});

server.listen(8765, () => {
  console.log('[SERVER] Running on http://localhost:8765');
  console.log('[SERVER] Root:', ROOT);
});
