package policy

import (
	"slices"

	"example.com/todo/pkg/auth"
	pb "example.com/todo/pkg/pb"
)

var sharedKinds = []string{"shared", "team"}

func CanEdit(ui *auth.UserInfo, todo *pb.Todo) bool {
	if ui.IsAdmin() {
		return true
	}
	if slices.Contains(sharedKinds, todo.GetKind()) {
		return false
	}
	if !slices.Contains(ui.GetListIds(), todo.GetListId()) {
		return false
	}
	return todo.GetOwner() == ui.GetSubject()
}
