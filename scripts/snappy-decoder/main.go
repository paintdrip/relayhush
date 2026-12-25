// Offline RAW Snappy block decoder for the isolated verifier spike only.
package main

import (
	"io"
	"os"

	"github.com/klauspost/compress/snappy"
)

const limit = 8 * 1024 * 1024

func run(in io.Reader, out io.Writer) bool {
	raw, err := io.ReadAll(io.LimitReader(in, limit+1))
	if err != nil || len(raw) == 0 || len(raw) > limit {
		return false
	}
	n, err := snappy.DecodedLen(raw)
	if err != nil || n <= 0 || n > limit {
		return false
	}
	decoded, err := snappy.Decode(make([]byte, n), raw)
	if err != nil || len(decoded) != n {
		return false
	}
	written, err := out.Write(decoded)
	return err == nil && written == n
}

func main() {
	if !run(os.Stdin, os.Stdout) {
		// No byte content, error values or environment in diagnostics.
		os.Exit(1)
	}
}
