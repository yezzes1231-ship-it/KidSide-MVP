export const MAX_AUDIO_BYTES = 134217728;
export const AUDIO_TYPES = ['audio/webm', 'audio/mp4', 'audio/mpeg', 'audio/wav'];

export function recordingMimeType() {
  if (typeof MediaRecorder === 'undefined') return undefined;
  return ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find(type => MediaRecorder.isTypeSupported(type));
}

export async function decodeDuration(blob: Blob) {
  if (!blob.size) throw new Error('这个音频是空文件，请选择有声音的音频。');
  if (blob.size > MAX_AUDIO_BYTES) throw new Error('音频超过本版 128 MB 的文件上限，请选择较小的文件。');
  // Decode actual bytes; file extensions and browser-provided MIME are not proof of audio.
  const context = new AudioContext();
  try {
    const decoded = await context.decodeAudioData(await blob.arrayBuffer());
    if (!decoded.length || decoded.duration <= 0) throw new Error('音频中没有可播放的内容。');
    return Math.round(decoded.duration * 1000);
  } catch {
    throw new Error('无法读取这份音频。请选择可播放的 WebM、M4A、MP3 或 WAV 音频；其他浏览器的格式支持可能不同。');
  } finally {
    await context.close();
  }
}

export function microphoneError(error: unknown) {
  const name = error instanceof DOMException ? error.name : '';
  if (name === 'NotAllowedError' || name === 'SecurityError') return '麦克风权限未开启。请在浏览器地址栏的站点权限及系统麦克风设置中允许访问，再点击重试；也可以导入已有音频。';
  if (name === 'NotFoundError') return '没有找到麦克风。请连接麦克风后重试，或导入已有音频。';
  if (name === 'NotReadableError') return '麦克风可能正被其他应用占用。请关闭占用它的应用后重试，或导入已有音频。';
  return '麦克风暂时无法启动。请检查设备和浏览器设置后重试，或导入已有音频。';
}
