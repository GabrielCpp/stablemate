package main

import (
	"errors"

	"google.golang.org/grpc"
)

func main() {
	if wiring(nil) != nil {
		return
	}
}

func wiring(info *grpc.UnaryServerInfo) error {
	if info.FullMethod == "/todo.Health" {
		return nil
	}
	return errors.New("unknown method")
}
