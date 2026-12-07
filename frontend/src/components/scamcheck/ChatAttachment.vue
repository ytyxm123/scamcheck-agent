<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import api from '@/js/http/api.js'
const props=defineProps({artifact:{type:Object,required:true},caseId:{type:String,required:true}})
const url=ref('');let disposed=false
onMounted(async()=>{if(props.artifact.artifact_type!=='image'||!props.artifact.original_available)return;try{const r=await api.get(`/api/scamcheck/cases/${props.caseId}/artifacts/${props.artifact.artifact_id}/content/`,{responseType:'blob'});if(!disposed)url.value=URL.createObjectURL(r.data)}catch{}})
onBeforeUnmount(()=>{disposed=true;if(url.value)URL.revokeObjectURL(url.value)})
</script>
<template><img v-if="url" :src="url" :alt="artifact.original_filename" class="attachment-thumbnail"><span v-else>▤</span></template>
<style scoped>.attachment-thumbnail{width:38px;height:38px;border-radius:6px;object-fit:cover}</style>
