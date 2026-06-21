`timescale 1ns/1ps

module stimulus_generator #(
    parameter integer TS1_CYCLES = 10000,
    parameter integer TS2_CYCLES = 100
)(
    input  wire [31:0] sample_index,
    output reg  signed [15:0] x1_q10,
    output reg  signed [15:0] x2_q10,
    output reg  signed [15:0] x3_q10
);

    integer phase1;
    integer phase2;
    integer x1_calc;
    integer x2_calc;

    always @* begin
        phase1 = sample_index % TS1_CYCLES;
        if (phase1 < (TS1_CYCLES / 2)) begin
            x1_calc = ((phase1 * 1000) + (TS1_CYCLES / 4)) / (TS1_CYCLES / 2);
        end else begin
            x1_calc = (((TS1_CYCLES - phase1) * 1000) + (TS1_CYCLES / 4)) /
                      (TS1_CYCLES / 2);
        end

        phase2 = sample_index % TS2_CYCLES;
        x2_calc = ((phase2 * 2000) + (TS2_CYCLES / 2)) / TS2_CYCLES;

        x1_q10 = x1_calc[15:0];
        x2_q10 = x2_calc[15:0];
        x3_q10 = (x1_calc >= x2_calc) ? 16'sd1000 : 16'sd0;
    end

endmodule
