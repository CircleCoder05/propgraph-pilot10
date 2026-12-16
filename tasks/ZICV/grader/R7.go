package imaging

import "testing"

func Test_R7_F1(t *testing.T) {
	src := strip(80, 150, 250)
	check(t, Cascade3x3(src, [9]float64{4: 2}, [9]float64{4: 0.5}, nil), 80, 128, 128)
	if src.Pix[0] != 80 || src.Pix[4] != 150 || src.Pix[8] != 250 || src.Bounds().Min.X != 9 {
		t.Fatal("source changed")
	}
}
func Test_R7_F2(t *testing.T) {
	src := strip(8, 30, 90)
	opts := &ConvolveOptions{Bias: 7, Abs: true}
	check(t, Cascade3x3(src, [9]float64{4: -1}, left, opts), 15, 15, 37)
	if opts.Bias != 7 {
		t.Fatal("mutated")
	}
}
func Test_R7_X1(t *testing.T) {
	src := strip(10, 20, 30, 40)
	area := src.Bounds()
	area.Min.X++
	area.Max.X--
	opts := &ConvolveOptions{Region: &area}
	check(t, Cascade3x3(src, right, left, opts), 20, 30)
	if area.Min.X != 10 {
		t.Fatal("region")
	}
}
