from django.urls import path
from .views import CaseList, CaseDetail, UploadArtifact, ArtifactContent, ArtifactDelete, SubmitMessage, JobDetail, JobEvents
from .chat_views import ChatTurn,CancelChat,ChatEvents

urlpatterns=[
    path('cases/<uuid:case_id>/turns/',ChatTurn.as_view()),
    path('jobs/<uuid:job_id>/cancel/',CancelChat.as_view()),path('jobs/<uuid:job_id>/chat-events/',ChatEvents.as_view()),
    path('cases/',CaseList.as_view()),path('cases/<uuid:case_id>/',CaseDetail.as_view()),
    path('cases/<uuid:case_id>/artifacts/',UploadArtifact.as_view()),
    path('cases/<uuid:case_id>/artifacts/<uuid:artifact_id>/content/',ArtifactContent.as_view()),
    path('cases/<uuid:case_id>/artifacts/<uuid:artifact_id>/',ArtifactDelete.as_view()),
    path('cases/<uuid:case_id>/messages/',SubmitMessage.as_view()),
    path('jobs/<uuid:job_id>/',JobDetail.as_view()),path('jobs/<uuid:job_id>/events/',JobEvents.as_view()),
]
