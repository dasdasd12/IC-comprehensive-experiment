`timescale 1ns/1ps

module tb_ic_experiment;

    parameter integer SIM_CYCLES = 30000;

    localparam integer CLK_PERIOD_NS = 10;
    localparam real ALPHA_REAL = 0.0009995001666250083;
    localparam integer ERROR_LIMIT_Q10 = 8;

    reg clk;
    reg rst_n;
    reg [31:0] sample_index;

    wire signed [15:0] x1_q10;
    wire signed [15:0] x2_q10;
    wire signed [15:0] x3_q10;

    wire signed [15:0] y1_q10;
    wire signed [15:0] y2_q10;
    wire signed [15:0] y3_q10;

    wire signed [15:0] y1_stage1_dbg;
    wire signed [15:0] y2_stage1_dbg;
    wire signed [15:0] y3_stage1_dbg;
    wire signed [15:0] y1_stage2_dbg;
    wire signed [15:0] y2_stage2_dbg;
    wire signed [15:0] y3_stage2_dbg;

    integer i;
    integer failures;
    integer max_err1_q10;
    integer max_err2_q10;
    integer max_err3_q10;
    real ref1_s1;
    real ref1_s2;
    real ref2_s1;
    real ref2_s2;
    real ref3_s1;
    real ref3_s2;

    stimulus_generator stim (
        .sample_index(sample_index),
        .x1_q10(x1_q10),
        .x2_q10(x2_q10),
        .x3_q10(x3_q10)
    );

    rc2_lowpass dut_x1 (
        .clk(clk),
        .rst_n(rst_n),
        .x_q10(x1_q10),
        .y_q10(y1_q10),
        .stage1_q10_dbg(y1_stage1_dbg),
        .stage2_q10_dbg(y1_stage2_dbg)
    );

    rc2_lowpass dut_x2 (
        .clk(clk),
        .rst_n(rst_n),
        .x_q10(x2_q10),
        .y_q10(y2_q10),
        .stage1_q10_dbg(y2_stage1_dbg),
        .stage2_q10_dbg(y2_stage2_dbg)
    );

    rc2_lowpass dut_x3 (
        .clk(clk),
        .rst_n(rst_n),
        .x_q10(x3_q10),
        .y_q10(y3_q10),
        .stage1_q10_dbg(y3_stage1_dbg),
        .stage2_q10_dbg(y3_stage2_dbg)
    );

    initial begin
        clk = 1'b0;
        forever #(CLK_PERIOD_NS / 2) clk = ~clk;
    end

    function integer round_real_to_q10;
        input real value;
        real scaled;
        begin
            scaled = value * 10.0;
            if (scaled >= 0.0) begin
                round_real_to_q10 = $rtoi(scaled + 0.5);
            end else begin
                round_real_to_q10 = -$rtoi((-scaled) + 0.5);
            end
        end
    endfunction

    function integer abs_int;
        input integer value;
        begin
            abs_int = (value < 0) ? -value : value;
        end
    endfunction

    task update_ref;
        input integer in_q10;
        inout real s1;
        inout real s2;
        real in_value;
        real next_s1;
        real next_s2;
        begin
            in_value = in_q10 / 10.0;
            next_s1 = s1 + (ALPHA_REAL * (in_value - s1));
            next_s2 = s2 + (ALPHA_REAL * (next_s1 - s2));
            s1 = next_s1;
            s2 = next_s2;
        end
    endtask

    task check_sample;
        input [31:0] idx;
        input [8*2:1] name;
        input signed [15:0] got_q10;
        input real expected_value;
        inout integer max_err_q10;
        integer expected_q10;
        integer err_q10;
        begin
            expected_q10 = round_real_to_q10(expected_value);
            err_q10 = abs_int(got_q10 - expected_q10);
            if (err_q10 > max_err_q10) begin
                max_err_q10 = err_q10;
            end
            if (err_q10 > ERROR_LIMIT_Q10) begin
                failures = failures + 1;
                if (failures <= 12) begin
                    $display("[CHECK FAIL] sample=%0d signal=%0s got=%0d expected=%0d err_q10=%0d",
                             idx, name, got_q10, expected_q10, err_q10);
                end
            end
        end
    endtask

    initial begin
        $dumpfile("tb_ic_experiment.vcd");
        $dumpvars(0, tb_ic_experiment);

        rst_n = 1'b0;
        sample_index = 32'd0;
        failures = 0;
        max_err1_q10 = 0;
        max_err2_q10 = 0;
        max_err3_q10 = 0;
        ref1_s1 = 0.0;
        ref1_s2 = 0.0;
        ref2_s1 = 0.0;
        ref2_s2 = 0.0;
        ref3_s1 = 0.0;
        ref3_s2 = 0.0;

        repeat (8) @(negedge clk);
        rst_n = 1'b1;

        for (i = 0; i < SIM_CYCLES; i = i + 1) begin
            sample_index = i;
            @(posedge clk);

            update_ref(x1_q10, ref1_s1, ref1_s2);
            update_ref(x2_q10, ref2_s1, ref2_s2);
            update_ref(x3_q10, ref3_s1, ref3_s2);

            #1;
            check_sample(i, "x1", y1_q10, ref1_s2, max_err1_q10);
            check_sample(i, "x2", y2_q10, ref2_s2, max_err2_q10);
            check_sample(i, "x3", y3_q10, ref3_s2, max_err3_q10);
        end

        $display("[SUMMARY] cycles=%0d alpha_real=%0.16f alpha_q24=16769/16777216",
                 SIM_CYCLES, ALPHA_REAL);
        $display("[SUMMARY] max_err_q10: x1=%0d x2=%0d x3=%0d limit=%0d",
                 max_err1_q10, max_err2_q10, max_err3_q10, ERROR_LIMIT_Q10);

        if (failures == 0) begin
            $display("[PASS] RC2 low-pass outputs match the real-valued z-domain reference within tolerance.");
        end else begin
            $display("[FAIL] total_failures=%0d", failures);
            $fatal(1, "Simulation checks failed.");
        end

        $finish;
    end

endmodule
