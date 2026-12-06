package app

import (
	"context"
	"errors"
	"log"

	"example.com/todo/pkg/auth"
	"example.com/todo/pkg/policy"
	"example.com/todo/pkg/store"
	pb "example.com/todo/pkg/pb"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"
)

func (s *Server) UpdateTodo(ctx context.Context, req *pb.UpdateTodoRequest) (*pb.UpdateTodoResponse, error) {
	ui, err := auth.UserInfoFromContext(ctx)
	if err != nil {
		return nil, err
	}
	todo, err := s.store.GetTodo(ctx, req.GetId())
	if err != nil {
		if errors.Is(err, store.ErrNotFound) {
			return nil, status.Error(codes.NotFound, "no such todo")
		}
		return nil, err
	}
	if !policy.CanEdit(ui, todo) {
		return nil, status.Error(codes.PermissionDenied, "not yours")
	}
	if req.GetNote() != "" {
		log.Println("note given")
	}
	resp := &pb.UpdateTodoResponse{}
	if s.flags.BoolVariation(ctx, "todo-labels", false) {
		resp.Label = req.GetLabel()
	}
	if todo.GetDone() {
		s.bus.Publish(ctx, todo)
	}
	if err := s.store.PutTodo(ctx, todo); err != nil {
		return nil, err
	}
	return resp, nil
}
