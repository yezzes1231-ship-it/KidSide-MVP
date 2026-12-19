#!/bin/zsh
set -eu
cd -- "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x node_modules/.bin/vite || ! -x .venv/bin/python ]]; then
  print '缺少项目依赖。请先在项目目录安装 npm 和 Python 依赖。'
  exit 1
fi
url="http://localhost:5173/"
backend_pid=""
cleanup() {
  if [[ -n "$backend_pid" ]]; then
    kill "$backend_pid" 2>/dev/null || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
if ! /usr/sbin/lsof -nP -iTCP:8787 -sTCP:LISTEN -t >/dev/null; then
  .venv/bin/python -m backend.web_server &
  backend_pid=$!
  for attempt in {1..40}; do
    if ! kill -0 "$backend_pid" 2>/dev/null; then
      print '录音分析服务未能启动，请检查上面的提示。'
      exit 1
    fi
    if /usr/bin/curl --noproxy '*' -s --max-time 1 http://127.0.0.1:8787/ -o /dev/null; then break; fi
    sleep 0.2
  done
fi
print "陪你教 Web 版    $url"
print '请保持窗口开启，按 Control-C 可停止本次启动的服务。'
if /usr/sbin/lsof -nP -iTCP:5173 -sTCP:LISTEN -t >/dev/null; then
  if ! /usr/bin/curl --noproxy '*' -fsS --max-time 3 "$url" | grep -q '<title>KidSide陪你教'; then
    print '端口 5173 已被其他应用占用，请先关闭占用该端口的服务。'
    exit 1
  fi
  /usr/bin/open "$url"
  if [[ -n "$backend_pid" ]]; then wait "$backend_pid"; fi
else
  cd frontend
  ../node_modules/.bin/vite --host 127.0.0.1 --open "$url"
fi
