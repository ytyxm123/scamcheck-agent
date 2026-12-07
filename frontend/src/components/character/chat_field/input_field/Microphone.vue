<script setup>
import KeyboardIcons from "@/components/character/chat_field/icons/KeyboardIcons.vue";
import {onBeforeUnmount, onMounted, ref} from "vue";
import {MicVAD} from "@ricky0123/vad-web";
import api from "@/js/http/api.js";
import CONFIG_API from "@/js/config/config.js";
import {vadRuntimePaths} from "@/js/config/vadAssets.js";

const emit = defineEmits(['close','stop','send'])
const isSpeaking = ref(false)
const errorMessage = ref('')
const initializing = ref(true)
let disposed = false

let vadInstance = null;

const startRecording = async () => {
  const baseUrl = CONFIG_API.VAD_URL
  errorMessage.value = ''
  initializing.value = true
  try {
    vadInstance = await MicVAD.new({
      baseAssetPath: baseUrl,
      onSpeechStart: () => {
        errorMessage.value = '';
        isSpeaking.value = true;
        emit('stop')
      },
      onSpeechEnd: (audio) => {
        isSpeaking.value = false;
        const pcm16 = float32ToInt16(audio);
        sendToBackend(pcm16);
      },
      ortConfig: (ort) => {
        ort.env.wasm.wasmPaths = vadRuntimePaths(baseUrl, window.location.href);
        // The demo does not require cross-origin isolation or worker threads.
        ort.env.wasm.numThreads = 1;
        ort.env.logLevel = "error";
      },
      positiveSpeechThreshold: 0.8,
      negativeSpeechThreshold: 0.65,
      minSpeechFrames: 5,
      redemptionFrames: 5,
    });

    if (disposed) {
      await vadInstance.destroy();
      vadInstance = null;
      return;
    }
    await vadInstance.start();
  } catch (e) {
    errorMessage.value = '语音初始化失败，请刷新页面重试或切换文字输入';
    console.error("VAD 初始化失败:", e);
  } finally {
    initializing.value = false;
  }
};
// 将 Float32 转 PCM 16-bit
const float32ToInt16 = (float32Array) => {
  const buffer = new Int16Array(float32Array.length);
  for (let i = 0; i < float32Array.length; i++) {
    let s = Math.max(-1, Math.min(1, float32Array[i]));
    buffer[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return buffer.buffer;
};

const sendToBackend = async (arrayBuffer) => {// 将音频发送到后端
  const blob = new Blob([arrayBuffer], { type: "audio/pcm" });
  const formData = new FormData();
  formData.append("audio", blob,'voice.pcm');
  try{
    const res = await api.post('/api/friend/message/asr/asr/',formData)
    const data = res.data;
    if(data.result==='success'){
        emit('send',null,data.text)
    } else {
        errorMessage.value = data.result || '语音识别失败，请重新录音';
    }
  }catch(e){
    errorMessage.value = e.response?.data?.result || '语音识别暂时不可用，请重试或切换文字输入';
    console.error(e);
  }
};

onMounted(() => {
  startRecording()
})

onBeforeUnmount(() => {
  disposed = true;
  if (vadInstance) {
    vadInstance.destroy()
    vadInstance = null
  }
})

</script>

<template>
<div class="absolute bottom-4 left-2 h-12 w-86 flex items-center bg-black/30 backdrop-blur-sm rounded-2xl">
        <div v-if="isSpeaking" class="flex items-center justify-center gap-1 h-6 flex-1">
        <div
          v-for="i in 32" :key="i"
          class="w-0.5 bg-blue-400 rounded-full animate-wave"
          :style="{ animationDelay: `${i * 0.1}s` }"
        ></div>
      </div>
    <div v-else class="text-white/50 text-base w-full text-center">
      {{ errorMessage || (initializing ? '正在加载语音组件…' : '语音输入') }}
    </div>
    <div @click="emit('close')" class="absolute right-2 w-8 h-8 flex items-center justify-center cursor-pointer">
         <KeyboardIcons/>
    </div>
</div>
</template>

<style scoped>
.animate-wave {
  height: 4px;
  animation: wave-animation 0.6s ease-in-out infinite alternate;
}

@keyframes wave-animation {
  0% { height: 4px; opacity: 0.3; }
  100% { height: 20px; opacity: 1; }
}
</style>
