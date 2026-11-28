package main

// Console QR rendering for the pairing flow, built on rsc.io/qr (BSD-3-Clause,
// already used for /api/pairing/qr.png). Replaces github.com/mdp/qrterminal,
// whose v1.0.1 module ships without a license file.

import (
	"fmt"
	"io"
	"strings"

	"rsc.io/qr"
)

const qrQuietZone = 2

// printTerminalQR writes code to w as a QR made of Unicode half blocks, two
// modules per character row, dark modules drawn as spaces on a light
// background so it scans on both dark and light terminals.
func printTerminalQR(w io.Writer, text string) error {
	code, err := qr.Encode(text, qr.L)
	if err != nil {
		return err
	}
	dark := func(x, y int) bool {
		if x < 0 || y < 0 || x >= code.Size || y >= code.Size {
			return false
		}
		return code.Black(x, y)
	}
	var b strings.Builder
	for y := -qrQuietZone; y < code.Size+qrQuietZone; y += 2 {
		for x := -qrQuietZone; x < code.Size+qrQuietZone; x++ {
			top, bottom := dark(x, y), dark(x, y+1)
			switch {
			case top && bottom:
				b.WriteRune(' ')
			case top:
				b.WriteRune('▄')
			case bottom:
				b.WriteRune('▀')
			default:
				b.WriteRune('█')
			}
		}
		b.WriteByte('\n')
	}
	_, err = fmt.Fprint(w, b.String())
	return err
}
