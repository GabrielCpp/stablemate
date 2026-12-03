package main

import (
	"fmt"
	"os"
	"time"

	"github.com/launchdarkly/go-sdk-common/v3/ldcontext"
	ld "github.com/launchdarkly/go-server-sdk/v7"
	"github.com/launchdarkly/go-server-sdk/v7/interfaces"
	"github.com/launchdarkly/go-server-sdk/v7/ldcomponents"
)

func main() {
	mode := os.Args[1]
	base := os.Args[2]
	flag := os.Args[3]
	user := os.Args[4]
	config := ld.Config{
		ServiceEndpoints: interfaces.ServiceEndpoints{Polling: base, Events: base, Streaming: base},
		Events:           ldcomponents.SendEvents().FlushInterval(time.Hour),
		Logging:          ldcomponents.NoLogging(),
	}
	if mode == "poll" {
		config.DataSource = ldcomponents.PollingDataSource()
	}
	client, err := ld.MakeCustomClient("sdk-key", config, 10*time.Second)
	if err != nil {
		fmt.Println("error", err)
		os.Exit(1)
	}
	context := ldcontext.New(user)
	last, _ := client.StringVariation(flag, context, "default")
	fmt.Println(last)
	if mode == "stream" {
		deadline := time.Now().Add(20 * time.Second)
		for time.Now().Before(deadline) {
			value, _ := client.StringVariation(flag, context, "default")
			if value != last {
				last = value
				fmt.Println(value)
				break
			}
			time.Sleep(10 * time.Millisecond)
		}
	}
	client.Flush()
	time.Sleep(time.Second)
	client.Close()
}
