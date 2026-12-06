package store

import pb "example.com/todo/pkg/pb"

func (m *Memory) GetTodo(id string) (*pb.Todo, error) {
	rec := m.items[id]
	if rec.GetArchived() {
		return nil, ErrGone
	}
	return rec, nil
}
