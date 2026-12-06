package app

import (
	"context"

	"example.com/todo/pkg/validate"
	pb "example.com/todo/pkg/pb"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"
)

func (s *Server) ArchiveTodo(ctx context.Context, req *pb.ArchiveTodoRequest) (*pb.ArchiveTodoResponse, error) {
	if req.GetReason() == "" {
		return nil, status.Error(codes.InvalidArgument, "reason required")
	}
	_, err := s.store.GetTodo(ctx, req.GetId())
	if status.Code(err) == codes.NotFound {
		return nil, status.Error(codes.NotFound, "no such todo")
	}
	if isClosed() {
		return nil, status.Error(codes.FailedPrecondition, "closed")
	}
	if validate.Banned(req.GetReason()) {
		return nil, status.Error(codes.InvalidArgument, "banned reason")
	}
	return &pb.ArchiveTodoResponse{}, nil
}

func isClosed() bool {
	return false
}
