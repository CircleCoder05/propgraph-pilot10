package imaging

import (
	"image"
	"testing"
)

func strip(values ...uint8) *image.NRGBA {
	frame := image.NewNRGBA(image.Rect(8, 6, 8+len(values)+2, 8))
	result := frame.SubImage(image.Rect(9, 7, 9+len(values), 8)).(*image.NRGBA)
	for index, value := range values {
		copy(result.Pix[4*index:], []byte{value, value, value, 255})
	}
	return result
}
func check(t *testing.T, img *image.NRGBA, values ...uint8) {
	t.Helper()
	if img.Bounds() != image.Rect(0, 0, len(values), 1) {
		t.Fatal(img.Bounds())
	}
	for index, value := range values {
		for channel := 0; channel < 3; channel++ {
			if img.Pix[4*index+channel] != value {
				t.Fatalf("got %v want %v", img.Pix, values)
			}
		}
	}
}
func box() *image.NRGBA {
	frame := image.NewNRGBA(image.Rect(0, 0, 1, 3))
	copy(frame.Pix, strip(10, 20, 40).Pix[:12])
	return frame
}

var left = [9]float64{3: 1}
var right = [9]float64{5: 1}
var avg = [9]float64{3: 1, 4: 1, 5: 1}
