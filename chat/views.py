from rest_framework import viewsets, status, generics
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.contrib.auth.models import User
from django.db.models import Q
from .models import ChatRoom, Message, UserProfile
from .serializers import (
    ChatRoomSerializer, MessageSerializer, UserSerializer,
    ChatRoomCreateSerializer, UserRegistrationSerializer
)

class UserRegistrationView(generics.CreateAPIView):
    """Endpoint pour l'inscription"""
    queryset = User.objects.all()
    serializer_class = UserRegistrationSerializer
    permission_classes = [AllowAny]


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    """Liste et recherche d'utilisateurs"""
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['get'])
    def search(self, request):
        """Rechercher des utilisateurs par nom"""
        query = request.query_params.get('q', '')
        if query:
            users = User.objects.filter(
                Q(username__icontains=query) | Q(email__icontains=query)
            ).exclude(id=request.user.id)[:10]
        else:
            users = User.objects.exclude(id=request.user.id)[:10]
        
        serializer = self.get_serializer(users, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def me(self, request):
        """Obtenir les infos de l'utilisateur connecté"""
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)


class ChatRoomViewSet(viewsets.ModelViewSet):
    """Gestion des conversations"""
    serializer_class = ChatRoomSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        """Obtenir uniquement les conversations de l'utilisateur"""
        return ChatRoom.objects.filter(
            participants=self.request.user
        ).prefetch_related('participants', 'messages')
    
    def create(self, request):
        """Créer ou récupérer une conversation"""
        serializer = ChatRoomCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        participant_id = serializer.validated_data['participant_id']
        is_group = serializer.validated_data.get('is_group', False)
        
        participant = User.objects.get(id=participant_id)
        
        if not is_group:
            # Pour chat 1-to-1, vérifier si une conversation existe déjà
            existing_room = ChatRoom.objects.filter(
                is_group=False,
                participants=request.user
            ).filter(participants=participant).first()
            
            if existing_room:
                return Response(
                    ChatRoomSerializer(existing_room, context={'request': request}).data,
                    status=status.HTTP_200_OK
                )
        
        # Créer nouvelle conversation
        room = ChatRoom.objects.create(
            name=serializer.validated_data.get('name', ''),
            is_group=is_group
        )
        room.participants.add(request.user, participant)
        
        return Response(
            ChatRoomSerializer(room, context={'request': request}).data,
            status=status.HTTP_201_CREATED
        )
    
    @action(detail=True, methods=['post'])
    def mark_as_read(self, request, pk=None):
        """Marquer tous les messages comme lus"""
        room = self.get_object()
        room.messages.exclude(sender=request.user).update(is_read=True)
        return Response({'status': 'messages marked as read'})


class MessageViewSet(viewsets.ReadOnlyModelViewSet):
    """Liste des messages d'une conversation"""
    serializer_class = MessageSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        room_id = self.request.query_params.get('room_id')
        if room_id:
            return Message.objects.filter(
                room_id=room_id,
                room__participants=self.request.user
            ).select_related('sender')
        return Message.objects.none()


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_online_status(request):
    """Mettre à jour le statut en ligne"""
    is_online = request.data.get('is_online', False)
    profile, created = UserProfile.objects.get_or_create(user=request.user)
    profile.is_online = is_online
    profile.save()
    return Response({'status': 'updated'})