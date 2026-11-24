package main

import (
	"strings"
	"testing"

	"rsc.io/qr"
)

func TestPrintTerminalQR(t *testing.T) {
	const text = "2@test-pairing-code,abc,def,ghi"
	var sb strings.Builder
	if err := printTerminalQR(&sb, text); err != nil {
		t.Fatal(err)
	}
	code, _ := qr.Encode(text, qr.L)
	lines := strings.Split(strings.TrimRight(sb.String(), "\n"), "\n")
	full := code.Size + 2*qrQuietZone
	if want := (full + 1) / 2; len(lines) != want {
		t.Fatalf("rows = %d, want %d", len(lines), want)
	}
	for i, l := range lines {
		if n := len([]rune(l)); n != full {
			t.Fatalf("row %d width = %d, want %d", i, n, full)
		}
	}
	// Decode back: each char encodes two vertical modules.
	for y := 0; y < code.Size; y++ {
		row := []rune(lines[(y+qrQuietZone)/2])
		for x := 0; x < code.Size; x++ {
			c := row[x+qrQuietZone]
			upper := (y+qrQuietZone)%2 == 0
			var got bool
			switch c {
			case ' ':
				got = true
			case '▄':
				got = upper
			case '▀':
				got = !upper
			}
			if got != code.Black(x, y) {
				t.Fatalf("module (%d,%d) mismatch", x, y)
			}
		}
	}
}
