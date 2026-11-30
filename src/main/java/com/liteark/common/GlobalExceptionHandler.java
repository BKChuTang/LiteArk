package com.liteark.common;

import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpStatus;
import org.springframework.validation.BindException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

import java.util.UUID;

@Slf4j
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(BizException.class)
    public R<Void> handleBiz(BizException e) {
        return R.fail(e.getCode(), e.getMessage());
    }

    @ExceptionHandler({MethodArgumentNotValidException.class, BindException.class})
    public R<Void> handleValid(Exception e) {
        String msg = e instanceof MethodArgumentNotValidException
                ? ((MethodArgumentNotValidException) e).getBindingResult().getFieldError() == null
                    ? "参数校验失败"
                    : ((MethodArgumentNotValidException) e).getBindingResult().getFieldError().getDefaultMessage()
                : "参数绑定失败";
        return R.fail(msg);
    }

    @ExceptionHandler(Exception.class)
    public R<Void> handleOther(Exception e) {
        String trace = UUID.randomUUID().toString().replace("-", "").substring(0, 8);
        log.error("未处理异常[trace={}]", trace, e);
        return R.fail(500, "服务器内部错误，请联系管理员（编号 " + trace + "）");
    }

    @ExceptionHandler({IllegalArgumentException.class, MethodArgumentTypeMismatchException.class})
    public R<Void> handleBadRequest(Exception e) {
        return R.fail(400, "请求参数格式不正确");
    }
}
