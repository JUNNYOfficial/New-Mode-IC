// SPDX-License-Identifier: CC0-1.0
`timescale 1ns/1ps
module alu_exhaustive;
    reg [7:0] a, b;
    reg [2:0] op;
    wire [7:0] result;
    wire carry, overflow, zero, negative;
    reg [7:0] expected;
    reg expected_carry, expected_overflow;
    integer x, y, operation, wide, signed_result, vectors;

    alu dut (.A(a), .B(b), .opcode(op), .result(result),
             .carry_flag(carry), .overflow_flag(overflow),
             .zero_flag(zero), .negative_flag(negative));

    initial begin
        vectors = 0;
        for (operation = 0; operation < 8; operation = operation + 1)
            for (x = 0; x < 256; x = x + 1)
                for (y = 0; y < 256; y = y + 1) begin
                    a = x;
                    b = y;
                    op = operation;
                    expected_carry = 0;
                    expected_overflow = 0;
                    case (operation)
                        0, 1: begin
                            wide = operation == 0 ? x + y : x - y;
                            expected = wide[7:0];
                            expected_carry = operation == 0 ? wide > 255 : x >= y;
                            signed_result = $signed(a);
                            if (operation == 0)
                                signed_result = signed_result + $signed(b);
                            else
                                signed_result = signed_result - $signed(b);
                            expected_overflow = signed_result < -128 || signed_result > 127;
                        end
                        2: expected = a & b;
                        3: expected = a | b;
                        4: expected = a ^ b;
                        5: expected = ~(a & b);
                        6: begin expected = a << 1; expected_carry = a[7]; end
                        7: begin expected = a >> 1; expected_carry = a[0]; end
                    endcase
                    #1;
                    if ({result, carry, overflow, zero, negative} !==
                        {expected, expected_carry, expected_overflow, (expected == 0), expected[7]})
                        $fatal(1, "op=%0d a=%0d b=%0d result=%0d expected=%0d flags=%b%b%b%b",
                               op, a, b, result, expected, carry, overflow, zero, negative);
                    vectors = vectors + 1;
                end
        $display("PASS: %0d vectors", vectors);
        $finish;
    end
endmodule
